import base64
import io
import json
import zipfile

import odoo
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, new_test_user, tagged


def make_zip(files, top=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        for path, content in files.items():
            zf.writestr('%s/%s' % (top, path) if top else path, content)
    return base64.b64encode(buf.getvalue())


HTML = b'<!DOCTYPE html><html><head><link rel="stylesheet" href="assets/a.css"></head><body>%s</body></html>'


@tagged('post_install', '-at_install')
class TestEcoursesProjects(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Project = cls.env['ecourses.project']
        cls.Version = cls.env['ecourses.project.version']
        cls.free = cls.Project.create({'name': 'Muzikos kursas', 'slug': 'muzika', 'is_published': True})
        cls.v1 = cls.Version.create({
            'project_id': cls.free.id, 'name': 'v1', 'upload_filename': 'muzika.zip',
            'upload_file': make_zip({
                'index.html': HTML % b'V1',
                'assets/a.css': b'body{color:red}',
                'skyriai/01-garsai.html': HTML % b'Garsai',
                '__MACOSX/._index.html': b'junk',
            }, top='Muzikos teorijos kursas'),
        })
        cls.product = cls.env['product.product'].create({
            'name': 'KET 3D kursas', 'type': 'service', 'list_price': 19.0,
            'sale_ok': True, 'is_published': True,
        })
        cls.paid = cls.Project.create({
            'name': 'KET 3D', 'slug': 'ket-3d', 'is_paid': True, 'product_id': cls.product.id,
            'description': 'Sankryžos 3D', 'is_published': True,
        })
        cls.Version.create({
            'project_id': cls.paid.id, 'upload_filename': 'ket-sankryzos.html',
            'upload_file': base64.b64encode(HTML % b'KET'),
        })
        cls.portal = new_test_user(cls.env, login='mokinys', password='mokinys123', groups='base.group_portal')

    # --- ZIP / versijos -------------------------------------------------

    def test_zip_extracted(self):
        self.assertEqual(self.v1.entry_path, 'index.html')
        self.assertEqual(sorted(self.v1.file_ids.mapped('path')),
                         ['assets/a.css', 'index.html', 'skyriai/01-garsai.html'])
        self.assertEqual(self.free.current_version_id, self.v1)
        self.assertEqual(self.v1.file_ids.filtered(lambda f: f.path == 'assets/a.css').mimetype, 'text/css')

    def test_new_version_and_rollback(self):
        v2 = self.Version.create({
            'project_id': self.free.id, 'upload_filename': 'v2.zip',
            'upload_file': make_zip({'index.html': HTML % b'V2'}),
        })
        self.assertEqual(self.free.current_version_id, v2)
        self.assertTrue(v2.is_current)
        self.assertFalse(self.v1.is_current)
        res = self.url_open('/p/muzika/app/index.html')
        self.assertIn(b'V2', res.content)
        self.v1.action_make_current()
        res = self.url_open('/p/muzika/app/index.html')
        self.assertIn(b'V1', res.content)
        with self.assertRaises(ValidationError):
            self.v1.unlink()

    def test_bad_uploads(self):
        with self.assertRaises(ValidationError):
            self.Version.create({'project_id': self.free.id, 'upload_filename': 'x.zip',
                                 'upload_file': make_zip({'../evil.html': HTML % b'x'})})
        with self.assertRaises(ValidationError):
            self.Version.create({'project_id': self.free.id, 'upload_filename': 'x.zip',
                                 'upload_file': make_zip({'a.css': b'x'})})
        with self.assertRaises(ValidationError):
            self.Version.create({'project_id': self.free.id, 'upload_filename': 'x.pdf',
                                 'upload_file': base64.b64encode(b'%PDF-1.4')})

    def test_slug_validation(self):
        with self.assertRaises(ValidationError):
            self.Project.create({'name': 'Blogas', 'slug': 'Blogas Adresas'})

    # --- HTTP: nemokamas ------------------------------------------------

    def test_free_project_pages(self):
        res = self.url_open('/p/muzika')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'/p/muzika/app/index.html', res.content)
        res = self.url_open('/p/muzika/app/assets/a.css')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.headers['Content-Type'].startswith('text/css'))
        etag = res.headers['ETag']
        res = self.url_open('/p/muzika/app/assets/a.css', headers={'If-None-Match': etag})
        self.assertEqual(res.status_code, 304)
        res = self.url_open('/p/muzika/app/skyriai/01-garsai.html')
        self.assertIn(b'Garsai', res.content)
        self.assertEqual(self.url_open('/p/muzika/app/nera.html').status_code, 404)
        self.assertEqual(self.url_open('/p/muzika/app/../../web').status_code, 404)
        self.assertEqual(self.url_open('/p/nera-tokio').status_code, 404)
        res = self.url_open('/ecourses/project/%s/embed' % self.free.id)
        self.assertTrue(res.url.endswith('/p/muzika/app/index.html'))

    def test_unpublished_hidden(self):
        draft = self.Project.create({'name': 'Juodraštis', 'slug': 'juodrastis'})
        self.assertFalse(draft.is_published, 'Naujas projektas numatytai nepaskelbtas')
        self.Version.create({'project_id': draft.id, 'upload_filename': 'index.html',
                             'upload_file': base64.b64encode(HTML % b'Draft')})
        self.assertEqual(self.url_open('/p/juodrastis').status_code, 404)
        self.assertEqual(self.url_open('/p/juodrastis/app/index.html').status_code, 404)
        res = self.url_open('/ecourses/project/%s/embed' % draft.id)
        self.assertIn(b'data-ecourses-hidden', res.content)
        # Administratorius mato ir gali paskelbti per svetainės jungiklį
        self.authenticate('admin', 'admin')
        res = self.url_open('/p/juodrastis')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'/p/juodrastis/app/index.html', res.content)
        self.assertIn(b'data-main-object="ecourses.project(', res.content)
        self.assertIn(b'data-can-publish="True"', res.content)
        self.assertTrue(draft.website_publish_button())
        self.authenticate(None, None)
        self.assertEqual(self.url_open('/p/juodrastis').status_code, 200)

    # --- HTTP: mokamas --------------------------------------------------

    def test_paid_public(self):
        self.env['website'].get_current_website().account_on_checkout = 'optional'
        res = self.url_open('/p/ket-3d')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Prisijungti ir pirkti', res.text)
        self.assertNotIn('/p/ket-3d/app/', res.text)
        res = self.url_open('/p/ket-3d/app/index.html')
        self.assertTrue(res.url.endswith('/p/ket-3d/embed'))
        self.assertIn('Prisijungti ir pirkti', res.text)
        res = self.url_open('/p/ket-3d/buy')
        self.assertIn('/web/login', res.url)

    def test_paid_public_buy_when_account_mandatory(self):
        """Kai paskyra privaloma, neprisijungęs gali dėti į krepšelį (paskyra – prieš apmokėjimą)."""
        self.env['website'].get_current_website().account_on_checkout = 'mandatory'
        res = self.url_open('/p/ket-3d')
        self.assertNotIn('Prisijungti ir pirkti', res.text)
        self.assertIn('Pirkti', res.text)
        res = self.url_open('/p/ket-3d/buy', allow_redirects=False)
        self.assertTrue(res.headers['Location'].endswith('/shop/checkout?try_skip_step=true'), res.headers)
        res = self.url_open('/shop/cart')
        self.assertIn('KET 3D kursas', res.text)

    def test_paid_portal_buy_and_access(self):
        self.authenticate('mokinys', 'mokinys123')
        res = self.url_open('/p/ket-3d')
        self.assertIn('Pirkti', res.text)
        self.assertNotIn('/p/ket-3d/app/', res.text)
        res = self.url_open('/p/ket-3d/buy', allow_redirects=False)
        self.assertTrue(res.headers['Location'].endswith('/shop/checkout?try_skip_step=true'), res.headers)
        order = self.env['sale.order'].search([('partner_id', '=', self.portal.partner_id.id)], limit=1)
        self.assertEqual(order.order_line.product_id, self.product)
        self.assertEqual(order.order_line.product_uom_qty, 1)
        # Apmokėjus užsakymas patvirtinamas → turinys atsiveria
        order.action_confirm()
        res = self.url_open('/p/ket-3d')
        self.assertIn('/p/ket-3d/app/index.html', res.text)
        res = self.url_open('/p/ket-3d/app/index.html')
        self.assertIn(b'KET', res.content)
        self.assertIn('private', res.headers['Cache-Control'])

    def test_paid_manual_access(self):
        self.paid.access_partner_ids = self.portal.partner_id
        self.authenticate('mokinys', 'mokinys123')
        res = self.url_open('/p/ket-3d/app/index.html')
        self.assertIn(b'KET', res.content)

    # --- Progresas ------------------------------------------------------

    def _rpc(self, url, params):
        res = self.url_open(url, data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params}),
                            headers={'Content-Type': 'application/json'})
        return res.json()['result']

    def test_progress_api(self):
        self.assertEqual(self._rpc('/p/muzika/api/state', {}), {'login': False})
        self.authenticate('mokinys', 'mokinys123')
        self.assertEqual(self._rpc('/p/muzika/api/state', {'state': {'pts': 7, 'a': 1}}),
                         {'login': True, 'saved': True})
        self.assertEqual(self._rpc('/p/muzika/api/state', {})['state'], {'pts': 7, 'a': 1})
        progress = self.env['ecourses.project.progress'].search([('project_id', '=', self.free.id)])
        self.assertEqual(progress.points, 7)
        # Mokamo be prieigos – nesaugo
        self.assertEqual(self._rpc('/p/ket-3d/api/state', {'state': {'pts': 1}}), {'login': True, 'access': False})


@tagged('post_install', '-at_install')
class TestEcoursesSnippet(HttpCase):

    def test_snippet_tour(self):
        project = self.env['ecourses.project'].create({'name': 'Muzikos kursas', 'slug': 'muzika', 'is_published': True})
        self.env['ecourses.project.version'].create({
            'project_id': project.id, 'upload_filename': 'index.html',
            'upload_file': base64.b64encode(HTML % b'Muzika'),
        })
        self.start_tour(self.env['website'].get_client_action_url('/'), 'ecourses_project_snippet_tour', login='admin')
        page = self.env['website'].get_current_website().homepage_url or '/'
        view = self.env['website.page'].search([('url', '=', page)], limit=1).view_id \
            or self.env.ref('website.homepage')
        arch = self.env['ir.ui.view'].search([('key', '=', view.key)], order='id desc', limit=1).arch
        self.assertIn('data-project-id="%s"' % project.id, arch)
        self.assertNotIn('s_ecourses_project_frame', arch)

    def test_inner_snippet_listed(self):
        self.start_tour(self.env['website'].get_client_action_url('/'), 'ecourses_project_inner_snippet_tour', login='admin')


@tagged('post_install', '-at_install')
class TestEcoursesDemoLanding(HttpCase):
    """Demo režimas, aprašymo puslapis, gražus adresas, grįžimas po apmokėjimo, kursų puslapiai."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website'].get_current_website().account_on_checkout = 'mandatory'
        cls.product = cls.env['product.product'].create({
            'name': 'KET 3D kursas', 'type': 'service', 'list_price': 15.0, 'sale_ok': True, 'is_published': True,
        })
        cls.ket = cls.env['ecourses.project'].create({
            'name': 'KET 3D', 'slug': 'ket-3d', 'is_published': True, 'is_paid': True,
            'product_id': cls.product.id, 'demo_enabled': True, 'demo_sections': '1, 3',
            'landing_enabled': True, 'landing_url': '/ket-3d',
            'landing_headline': 'KET teorija 3D', 'landing_promise': 'Suprask, o ne iškalk.',
            'landing_benefits': '9 skyriai\n- 178 situacijos',
            'landing_media_ids': [(0, 0, {'video_url': 'https://youtu.be/abc123', 'name': 'Kaip veikia'})],
            'landing_faq_ids': [(0, 0, {'name': 'Ar reikia registruotis?', 'answer': 'Demo – ne.'})],
        })
        cls.env['ecourses.project.version'].create({
            'project_id': cls.ket.id, 'upload_filename': 'ket.html',
            'upload_file': base64.b64encode(HTML % b'KET APP'),
        })
        cls.music_product = cls.env['product.product'].create({
            'name': 'Muzikos teorija', 'type': 'service', 'list_price': 9.0, 'sale_ok': True, 'is_published': True,
        })
        cls.music = cls.env['ecourses.project'].create({
            'name': 'Muzikos teorija', 'slug': 'muzika', 'is_published': True, 'is_paid': True,
            'product_id': cls.music_product.id, 'demo_enabled': True,
            'demo_open_paths': 'index.html\nskyriai/01-*.html',
        })
        cls.env['ecourses.project.version'].create({
            'project_id': cls.music.id, 'upload_filename': 'm.zip',
            'upload_file': make_zip({
                'index.html': HTML % b'Muzika',
                'assets/a.css': b'body{}',
                'skyriai/01-garsai.html': HTML % b'Garsai',
                'skyriai/05-minorine.html': HTML % b'Minorine',
            }),
        })
        cls.portal = new_test_user(cls.env, login='pirkejas', password='pirkejas123', groups='base.group_portal')

    def test_landing_url_validation(self):
        for bad in ('/shop', 'ket 3d', '/a/b', '/KET'):
            with self.assertRaises(ValidationError):
                self.ket.copy({'slug': 'kopija', 'landing_url': bad})
        self.assertEqual(self.ket.website_url, '/ket-3d')

    def test_landing_page_public(self):
        res = self.url_open('/ket-3d')
        self.assertEqual(res.status_code, 200)
        for text in ('KET teorija 3D', 'Suprask, o ne iškalk.', 'Išbandyti nemokamai', '/p/ket-3d/demo',
                     '/p/ket-3d/buy', '178 situacijos', 'Ar reikia registruotis?', 'youtube-nocookie.com/embed/abc123'):
            self.assertIn(text, res.text)
        self.assertNotIn('/p/ket-3d/app/', res.text)
        # Senas adresas veda į gražų
        res = self.url_open('/p/ket-3d', allow_redirects=False)
        self.assertTrue(res.headers['Location'].endswith('/ket-3d'))
        # Neegzistuojantis adresas lieka 404
        self.assertEqual(self.url_open('/ket-3d-nera').status_code, 404)

    def test_demo_single_file_app(self):
        res = self.url_open('/p/ket-3d/demo')
        self.assertEqual(res.status_code, 200)
        self.assertIn('class="ecp-demobar"', res.text)
        self.assertIn('/p/ket-3d/app/index.html?demo=1', res.text)
        res = self.url_open('/p/ket-3d/app/index.html')
        self.assertIn(b'KET APP', res.content)
        self.assertIn(b'window.ecourses=', res.content)
        self.assertIn(b'"sections": [1, 3]', res.content)
        self.assertIn(b'ecourses_sdk.js', res.content)
        self.assertTrue(res.headers['ETag'].endswith('-demo2"'))
        self.assertEqual(self.url_open('/ecourses_projektai/static/src/sdk/ecourses_sdk.js').status_code, 200)

    def test_demo_app_support_detected(self):
        self.assertFalse(self.ket.demo_app_supported)
        self.env['ecourses.project.version'].create({
            'project_id': self.ket.id, 'upload_filename': 'ket.html',
            'upload_file': base64.b64encode(HTML % b'<script>window.ecourses&&ecourses.lock(b,2)</script>'),
        })
        self.ket.invalidate_recordset(['demo_app_supported'])
        self.assertTrue(self.ket.demo_app_supported)

    def test_demo_multi_file_paths(self):
        self.assertIn(b'Garsai', self.url_open('/p/muzika/app/skyriai/01-garsai.html').content)
        res = self.url_open('/p/muzika/app/skyriai/05-minorine.html')
        self.assertNotIn('Minorine', res.text)
        self.assertIn('pilnoje versijoje', res.text)
        self.assertIn('/p/muzika/buy', res.text)
        self.assertEqual(self.url_open('/p/muzika/app/assets/a.css').status_code, 200)

    def test_demo_disabled_hides_app(self):
        self.music.demo_enabled = False
        self.assertEqual(self.url_open('/p/muzika/demo').status_code, 404)
        res = self.url_open('/p/muzika/app/index.html')
        self.assertTrue(res.url.endswith('/p/muzika/embed'))

    def test_owner_sees_full_app_and_returns_after_payment(self):
        self.authenticate('pirkejas', 'pirkejas123')
        self.url_open('/p/ket-3d/buy', allow_redirects=False)
        order = self.env['sale.order'].search([('partner_id', '=', self.portal.partner_id.id)], limit=1)
        self.assertEqual(order.order_line.product_id, self.product)
        order.action_confirm()
        # Kaip po Stripe: Odoo nukreipia į /shop/confirmation su paskutinio užsakymo ID sesijoje
        self.session['sale_last_order_id'] = order.id
        odoo.http.root.session_store.save(self.session)
        res = self.url_open('/shop/confirmation', allow_redirects=False)
        self.assertTrue(res.headers['Location'].endswith('/ket-3d?nupirkta=1'), res.headers)
        res = self.url_open('/ket-3d?nupirkta=1')
        self.assertIn('Pilna versija atrakinta', res.text)
        self.assertIn('/p/ket-3d/app/index.html', res.text)
        self.assertNotIn('class="ecp-demobar"', res.text)
        res = self.url_open('/p/ket-3d/app/index.html')
        self.assertNotIn(b'window.ecourses=', res.content)
        res = self.url_open('/p/ket-3d/demo', allow_redirects=False)
        self.assertTrue(res.headers['Location'].endswith('/ket-3d'))
        # Mano kursai
        res = self.url_open('/my/kursai')
        self.assertIn('KET teorija 3D', res.text)
        self.assertIn('Atidaryti', res.text)
        self.assertNotIn('Muzikos teorija', res.text)

    def test_catalog(self):
        channel = self.env['slide.channel'].create({'name': 'Python video', 'is_published': True}) \
            if 'slide.channel' in self.env else None
        res = self.url_open('/kursai')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Interaktyvus kursas', res.text)
        self.assertIn('KET teorija 3D', res.text)
        self.assertIn('/p/ket-3d/demo', res.text)
        if channel:
            self.assertIn('Video kursas', res.text)
            self.assertIn('Python video', res.text)
            res = self.url_open('/kursai?tipas=interaktyvus')
            self.assertNotIn('Python video', res.text)
        res = self.url_open('/kursai?tipas=video')
        self.assertNotIn('KET teorija 3D', res.text)
