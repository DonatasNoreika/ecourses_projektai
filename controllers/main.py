import json
import logging
import re
from urllib.parse import quote


from odoo import http
from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale

_logger = logging.getLogger(__name__)

MAX_STATE_BYTES = 256 * 1024
SDK_URL = '/ecourses_projektai/static/src/sdk/ecourses_sdk.js?v=2'
HEAD_RE = re.compile(rb'<head(\s[^>]*)?>', re.IGNORECASE)


def _sitemap_projects(env, rule, qs):
    for project in env['ecourses.project'].sudo().search([('is_published', '=', True)]):
        loc = '/p/%s' % project.slug
        if not qs or qs.lower() in loc:
            yield {'loc': loc}


class EcoursesProjects(http.Controller):

    # ------------------------------------------------------------------
    # Pagalbinės
    # ------------------------------------------------------------------

    def _get_project(self, slug=None, project_id=None):
        """Grąžina projektą (sudo) arba tuščią įrašą, jei naudotojas jo neturi matyti."""
        Project = request.env['ecourses.project'].sudo()
        if project_id is not None:
            project = Project.browse(project_id).exists()
        else:
            project = Project.search([('slug', '=', slug)], limit=1)
        if not project or not project._is_visible(request.env.user):
            return Project
        return project

    def _has_access(self, project):
        return project._has_access(request.env.user)

    def _app_url(self, project):
        entry = project.current_version_id.entry_path or 'index.html'
        return '/p/%s/app/%s' % (project.slug, quote(entry))

    def _price_info(self, project):
        product = project.product_id
        website = self._website()
        currency = website.currency_id if website else product.currency_id
        price = product.lst_price
        try:
            info = product.with_context(website_id=website.id)._get_combination_info_variant()
            price = info.get('price', price)
            currency = info.get('currency') or currency
        except Exception:  # pragma: no cover - priklauso nuo eCommerce nustatymų
            _logger.debug('Nepavyko gauti kainos iš eCommerce', exc_info=True)
        return price, currency

    def _main_object(self, project):
        # Su main_object svetainės viršutinėje juostoje atsiranda jungiklis „Published“.
        return project.with_context(can_publish_unsudo_main_object=True)

    def _website(self):
        # Failų maršrutas nėra „website=True“, todėl request.website ten nėra.
        return getattr(request, 'website', None) or request.env['website'].sudo().get_current_website()

    def _project_url(self, project):
        return project.landing_url or '/p/%s' % project.slug

    def _purchase_values(self, project):
        price, currency = self._price_info(project) if project.product_id else (0.0, None)
        return {
            'project': project,
            'main_object': self._main_object(project),
            'price': price,
            'currency': currency,
            'price_text': currency.format(price) if currency else '',
            'is_public_user': request.env.user._is_public(),
            'login_required_to_buy': self._login_required_to_buy(),
            'buy_url': '/p/%s/buy' % project.slug,
            'demo_url': '/p/%s/demo' % project.slug if project._can_demo() else False,
            'login_url': '/web/login?redirect=%s' % quote(self._project_url(project)),
        }

    def _demo_config(self, project):
        """Duomenys, kuriuos demo režimu gauna projekto HTML (window.ecourses)."""
        values = self._purchase_values(project)
        return {
            'mode': 'demo',
            'project': project.name,
            'slug': project.slug,
            'sections': project._demo_section_list(),
            'buyUrl': values['buy_url'],
            'price': values['price_text'],
            'ctaText': project.landing_cta_text or 'Pirkti pilną versiją',
            'demoNote': project.demo_note or 'Demo versija',
            'pageUrl': self._project_url(project),
            'loginUrl': values['login_url'],
            'loggedIn': not request.env.user._is_public(),
        }

    def _inject_sdk(self, html, config):
        data = json.dumps(config, ensure_ascii=False).replace('</', '<\\/')
        snippet = ('<script>window.ecourses=Object.assign(window.ecourses||{},%s);</script>'
                   '<script src="%s"></script>' % (data, SDK_URL)).encode()
        match = HEAD_RE.search(html[:5000])
        if match:
            return html[:match.end()] + snippet + html[match.end():]
        return snippet + html

    def _render_project(self, project, demo=False):
        """Projekto puslapis: turinys, demo arba aprašymo (pardavimo) puslapis."""
        access = self._has_access(project) and not demo
        if not access and not (demo and project._can_demo()):
            if project.landing_enabled or project._can_demo():
                values = self._purchase_values(project)
                values['benefits'] = project._benefit_list()
                return request.render('ecourses_projektai.landing_page', values)
            return request.render('ecourses_projektai.purchase_page', self._purchase_values(project))
        if not project.current_version_id:
            return request.render('ecourses_projektai.empty_page', {
                'project': project, 'main_object': self._main_object(project)})
        app_url = self._app_url(project) + ('?demo=1' if demo else '')
        if not project.show_website_layout and not demo:
            return request.redirect(app_url)
        values = {
            'project': project,
            'main_object': self._main_object(project),
            'app_url': app_url,
            'demo': demo,
            'purchased': bool(request.params.get('nupirkta')),
        }
        if demo:
            values.update(self._purchase_values(project))
            values['app_url'] = app_url
        return request.render('ecourses_projektai.project_page', values)

    def _login_required_to_buy(self):
        """Ar neprisijungusiam reikia prisijungti prieš dedant į krepšelį.

        Kai svetainėje paskyra privaloma (Klientų paskyros = Privaloma), paskyra vis tiek bus
        sukurta arba prisijungta prieš apmokėjimą (su moduliu ecourses_checkout – viena
        registracijos forma), todėl prekę galima dėti į krepšelį iškart. Kitaip (galimas
        pirkimas be paskyros) pirkinys nebūtų susietas su paskyra ir turinys neatsivertų,
        todėl paliekamas reikalavimas prisijungti.
        """
        return (
            request.env.user._is_public()
            and self._website().account_on_checkout != 'mandatory'
        )

    def _serve_file(self, project, version, path, private, demo_config=None):
        File = request.env['ecourses.project.file'].sudo()
        file = version.sudo()._get_file(path) if path else File
        if not file and (not path or path.endswith('/')):
            file = version.sudo()._get_file((path or '') + 'index.html')
        if not file:
            raise request.not_found()
        headers = [
            ('Content-Type', file.mimetype + ('; charset=utf-8' if file.mimetype.startswith('text/') else '')),
            ('Cache-Control', 'private, no-cache' if private else 'no-cache'),
            ('ETag', '"%s"' % file.checksum),
            ('X-Frame-Options', 'SAMEORIGIN'),
            ('X-Content-Type-Options', 'nosniff'),
        ]
        is_html = file.mimetype == 'text/html'
        if demo_config and is_html:
            # Demo režimu HTML gauna window.ecourses – kitokia versija nei pilna, kitas ETag.
            headers[2] = ('ETag', '"%s-demo2"' % file.checksum)
            return request.make_response(self._inject_sdk(file._raw(), demo_config), headers=headers)
        if file.checksum and request.httprequest.if_none_match.contains(file.checksum):
            return request.make_response('', headers=headers, status=304)
        return request.make_response(file._raw(), headers=headers)

    # ------------------------------------------------------------------
    # Puslapiai
    # ------------------------------------------------------------------

    @http.route('/p/<string:slug>', type='http', auth='public', website=True, sitemap=_sitemap_projects)
    def project_page(self, slug, **kw):
        project = self._get_project(slug)
        if not project:
            raise request.not_found()
        if project.landing_url and not self._has_access(project):
            # Lankytojams rodomas gražus adresas (pvz. /ket-3d).
            return request.redirect(project.landing_url)
        return self._render_project(project)

    @http.route('/p/<string:slug>/demo', type='http', auth='public', website=True, sitemap=False)
    def project_demo(self, slug, **kw):
        """Nemokama demo versija – be registracijos."""
        project = self._get_project(slug)
        if not project or not project._can_demo():
            raise request.not_found()
        if self._has_access(project) and not project._is_manager():
            # Jau nupirkta – iškart pilna versija.
            return request.redirect(self._project_url(project))
        return self._render_project(project, demo=True)

    @http.route([
        '/p/<string:slug>/embed',
        '/ecourses/project/<int:project_id>/embed',
    ], type='http', auth='public', website=True, sitemap=False)
    def project_embed(self, slug=None, project_id=None, **kw):
        """Įterpimas į kitus puslapius (bloką „Projektas“): turinys arba pirkimo kortelė."""
        project = self._get_project(slug=slug, project_id=project_id)
        if not project:
            # Nepaskelbtas projektas: tuščias puslapis, blokas lankytojui pasislepia.
            return request.make_response(
                '<!DOCTYPE html><html><body data-ecourses-hidden="1"></body></html>',
                headers=[('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-cache')])
        if self._has_access(project) and project.current_version_id:
            return request.redirect(self._app_url(project))
        if project._can_demo():
            return request.redirect(self._app_url(project))
        values = self._purchase_values(project)
        values['has_access'] = self._has_access(project)
        return request.render('ecourses_projektai.purchase_embed', values)

    @http.route([
        '/p/<string:slug>/app',
        '/p/<string:slug>/app/<path:path>',
    ], type='http', auth='public', sitemap=False)
    def project_file(self, slug, path=None, **kw):
        project = self._get_project(slug)
        if not project or not project.current_version_id:
            raise request.not_found()
        has_access = self._has_access(project)
        demo = (not has_access or kw.get('demo')) and project._can_demo()
        if not has_access and not demo:
            if not path or path.lower().endswith(('.html', '.htm')):
                return request.redirect('/p/%s/embed' % project.slug)
            return request.make_response('Forbidden', status=403)
        if path is None:
            return request.redirect(self._app_url(project))
        if demo:
            if not project._demo_path_open(path):
                values = self._purchase_values(project)
                return request.render('ecourses_projektai.demo_locked', values, headers={
                    'Cache-Control': 'private, no-cache', 'X-Frame-Options': 'SAMEORIGIN'})
            return self._serve_file(project, project.current_version_id, path, private=True,
                                    demo_config=self._demo_config(project))
        return self._serve_file(project, project.current_version_id, path, private=project.is_paid)

    @http.route([
        '/p/<string:slug>/v/<int:version_id>',
        '/p/<string:slug>/v/<int:version_id>/<path:path>',
    ], type='http', auth='user', sitemap=False)
    def version_preview(self, slug, version_id, path=None, **kw):
        """Bet kurios versijos peržiūra administratoriams (prieš parodant ją visiems)."""
        if not request.env['ecourses.project']._is_manager():
            raise request.not_found()
        version = request.env['ecourses.project.version'].sudo().browse(version_id).exists()
        if not version or version.project_id.slug != slug:
            raise request.not_found()
        if path is None:
            return request.redirect('/p/%s/v/%s/%s' % (slug, version.id, quote(version.entry_path or '')))
        return self._serve_file(version.project_id, version, path, private=True)

    # ------------------------------------------------------------------
    # Pirkimas
    # ------------------------------------------------------------------

    @http.route('/p/<string:slug>/buy', type='http', auth='public', website=True, sitemap=False)
    def project_buy(self, slug, **kw):
        project = self._get_project(slug)
        if not project:
            raise request.not_found()
        if self._has_access(project):
            return request.redirect(self._project_url(project))
        if self._login_required_to_buy():
            # Pirkinys turi būti susietas su paskyra, kitaip turinys neatsivers.
            return request.redirect('/web/login?redirect=%s' % quote('/p/%s/buy' % project.slug))
        if not project.is_paid or not project.product_id:
            return request.redirect(self._project_url(project))
        order = request.website.sale_get_order(force_create=True)
        if order.state != 'draft':
            request.website.sale_reset()
            order = request.website.sale_get_order(force_create=True)
        order._cart_update(product_id=project.product_id.id, set_qty=1)
        request.session['website_sale_cart_quantity'] = order.cart_quantity
        # Vienu mygtuku – tiesiai į apmokėjimą (su ecourses_checkout neprisijungęs pirmiausia
        # užpildo trumpą registracijos formą). Krepšelis praleidžiamas.
        return request.redirect('/shop/checkout?try_skip_step=true')

    # ------------------------------------------------------------------
    # Progreso API (projekto HTML gali saugoti mokinio progresą Odoo)
    # ------------------------------------------------------------------

    @http.route('/p/<string:slug>/api/state', type='json', auth='public', methods=['POST'])
    def project_state(self, slug, state=None, **kw):
        user = request.env.user
        if user._is_public():
            return {'login': False}
        project = self._get_project(slug)
        if not project or not self._has_access(project):
            return {'login': True, 'access': False}
        Progress = request.env['ecourses.project.progress'].sudo()
        record = Progress.search([('project_id', '=', project.id), ('user_id', '=', user.id)], limit=1)
        if state is None:
            return {'login': True, 'state': json.loads(record.data) if record.data else None}
        if not isinstance(state, dict):
            return {'login': True, 'saved': False}
        data = json.dumps(state, ensure_ascii=False)
        if len(data.encode()) > MAX_STATE_BYTES:
            return {'login': True, 'saved': False}
        try:
            points = int(state.get('pts') or state.get('points') or 0)
        except (TypeError, ValueError):
            points = 0
        vals = {'data': data, 'points': max(points, 0)}
        if record:
            record.write(vals)
        else:
            Progress.create(dict(vals, project_id=project.id, user_id=user.id))
        return {'login': True, 'saved': True}


class EcoursesProjectsCheckout(WebsiteSale):

    @http.route()
    def shop_payment_confirmation(self, **post):
        """Po apmokėjimo – atgal į nupirktą projektą, kuris jau atrakintas."""
        order_id = request.session.get('sale_last_order_id')
        if order_id:
            order = request.env['sale.order'].sudo().browse(order_id).exists()
            if order and order.state == 'sale':
                projects = request.env['ecourses.project'].sudo().search([
                    ('is_paid', '=', True),
                    ('product_id', 'in', order.order_line.product_id.ids),
                ])
                project = projects.filtered(lambda p: p._has_access(request.env.user))[:1]
                if project:
                    url = project.landing_url or '/p/%s' % project.slug
                    return request.redirect(url + '?nupirkta=1')
        return super().shop_payment_confirmation(**post)
