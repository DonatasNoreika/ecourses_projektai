from odoo import http
from odoo.http import request

TYPE_VIDEO = 'video'
TYPE_INTERACTIVE = 'interaktyvus'


class EcoursesCatalog(http.Controller):
    """Bendras kursų puslapis (video kursai iš eLearning + interaktyvūs projektai) ir „Mano kursai“."""

    # ------------------------------------------------------------------
    # Kortelių duomenys
    # ------------------------------------------------------------------

    def _price_text(self, product):
        if not product:
            return ''
        website = request.website
        price, currency = product.lst_price, website.currency_id
        try:
            info = product.with_context(website_id=website.id)._get_combination_info_variant()
            price, currency = info.get('price', price), info.get('currency') or currency
        except Exception:  # pragma: no cover
            pass
        return currency.format(price)

    def _channel_card(self, channel, owned=None):
        user = request.env.user
        is_member = channel.is_member if owned is None else owned
        product = channel.product_id if 'product_id' in channel._fields else request.env['product.product']
        paid = channel.enroll == 'payment' and bool(product)
        card = {
            'type': TYPE_VIDEO,
            'type_label': 'Video kursas',
            'name': channel.name,
            'sequence': channel.sequence,
            'text': channel.description_short,
            'image': '/web/image/slide.channel/%s/image_512' % channel.id if channel.image_1920 else False,
            'url': channel.website_url,
            'price': self._price_text(product) if paid and not is_member else '',
            'owned': is_member,
            'buttons': [],
        }
        if is_member:
            card['buttons'].append(('Tęsti mokymąsi', channel.website_url, 'primary'))
        elif paid:
            card['buttons'].append(('Išbandyti', channel.website_url, 'outline-primary'))
            card['buttons'].append(('Pirkti', '/kursai/pirkti/%s' % channel.id, 'primary'))
        else:
            card['buttons'].append(('Pradėti', channel.website_url, 'primary'))
        return card

    def _project_card(self, project, owned=None):
        owned = project._has_access(request.env.user) if owned is None else owned
        url = project.landing_url or '/p/%s' % project.slug
        image = False
        if project.card_image:
            image = '/web/image/ecourses.project/%s/card_image' % project.id
        else:
            first = project.landing_media_ids.filtered('image')[:1]
            if first:
                image = '/web/image/ecourses.project.media/%s/image' % first.id
        card = {
            'type': TYPE_INTERACTIVE,
            'type_label': 'Interaktyvus kursas',
            'name': project.landing_headline or project.name,
            'sequence': project.sequence,
            'text': project.landing_promise or project.description,
            'image': image,
            'url': url,
            'price': self._price_text(project.product_id) if project.is_paid and not owned else '',
            'owned': owned,
            'buttons': [],
        }
        if owned or not project.is_paid:
            card['buttons'].append(('Atidaryti' if owned else 'Pradėti', url, 'primary'))
        else:
            if project._can_demo():
                card['buttons'].append(('Išbandyti', '/p/%s/demo' % project.slug, 'outline-primary'))
            elif project.landing_enabled:
                card['buttons'].append(('Daugiau', url, 'outline-primary'))
            if project.product_id:
                card['buttons'].append(('Pirkti', '/p/%s/buy' % project.slug, 'primary'))
        return card

    def _catalog_projects(self):
        return request.env['ecourses.project'].sudo().search([
            ('is_published', '=', True), ('catalog_enabled', '=', True),
        ])

    def _catalog_channels(self):
        if 'slide.channel' not in request.env:
            return []
        domain = [('website_published', '=', True)] + request.website.website_domain()
        return request.env['slide.channel'].search(domain)

    # ------------------------------------------------------------------
    # Puslapiai
    # ------------------------------------------------------------------

    @http.route('/kursai', type='http', auth='public', website=True, sitemap=True)
    def catalog(self, tipas=None, **kw):
        cards = []
        if tipas != TYPE_INTERACTIVE:
            cards += [self._channel_card(c) for c in self._catalog_channels()]
        if tipas != TYPE_VIDEO:
            cards += [self._project_card(p) for p in self._catalog_projects()]
        cards.sort(key=lambda c: (c['sequence'], c['name'].lower()))
        return request.render('ecourses_projektai.catalog_page', {
            'cards': cards,
            'tipas': tipas,
            'page_title': 'Kursai',
        })

    @http.route('/kursai/pirkti/<int:channel_id>', type='http', auth='public', website=True, sitemap=False)
    def buy_channel(self, channel_id, **kw):
        """Video kurso pirkimas vienu mygtuku – kaip projektų: tiesiai į apmokėjimą."""
        if 'slide.channel' not in request.env:
            raise request.not_found()
        channel = request.env['slide.channel'].search([('id', '=', channel_id), ('website_published', '=', True)])
        if not channel or channel.enroll != 'payment' or 'product_id' not in channel._fields or not channel.product_id:
            raise request.not_found()
        if channel.is_member:
            return request.redirect(channel.website_url)
        if request.env.user._is_public() and request.website.account_on_checkout != 'mandatory':
            return request.redirect('/web/login?redirect=/kursai/pirkti/%s' % channel.id)
        order = request.website.sale_get_order(force_create=True)
        if order.state != 'draft':
            request.website.sale_reset()
            order = request.website.sale_get_order(force_create=True)
        order._cart_update(product_id=channel.product_id.id, set_qty=1)
        request.session['website_sale_cart_quantity'] = order.cart_quantity
        return request.redirect('/shop/checkout?try_skip_step=true')

    @http.route('/my/kursai', type='http', auth='user', website=True, sitemap=False)
    def my_courses(self, **kw):
        user = request.env.user
        cards = []
        if 'slide.channel' in request.env:
            channels = request.env['slide.channel'].search([('is_member', '=', True)])
            cards += [self._channel_card(c, owned=True) for c in channels]
        projects = request.env['ecourses.project'].sudo().search([('is_published', '=', True), ('is_paid', '=', True)])
        cards += [self._project_card(p, owned=True) for p in projects if p._is_owned_by(user)]
        cards.sort(key=lambda c: c['name'].lower())
        return request.render('ecourses_projektai.my_courses_page', {
            'cards': cards,
            'page_name': 'ecourses_my_courses',
        })
