import fnmatch
import re
from urllib.parse import parse_qs, urlparse

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

LANDING_URL_RE = re.compile(r'^/[a-z0-9]+(?:-[a-z0-9]+)*$')
# Adresai, kurių negalima užimti aprašymo puslapiu (Odoo ir svetainės maršrutai).
RESERVED_URLS = {
    '/p', '/web', '/shop', '/odoo', '/website', '/my', '/slides', '/blog', '/event', '/forum',
    '/contactus', '/payment', '/mokausi', '/ecourses', '/robots', '/sitemap', '/longpolling',
    '/websocket', '/report', '/mail', '/calendar', '/survey', '/appointment', '/jobs', '/helpdesk',
    '/profile', '/groups', '/page', '/pricing', '/privacy', '/terms', '/unsubscribe',
}


def video_embed_url(url):
    """YouTube / Vimeo nuorodą paverčia įterpimo adresu (kitas paliekamas kaip yra)."""
    if not url:
        return False
    parsed = urlparse(url.strip())
    host = (parsed.netloc or '').lower().removeprefix('www.').removeprefix('m.')
    video_id = None
    if host in ('youtube.com', 'youtube-nocookie.com'):
        if parsed.path == '/watch':
            video_id = parse_qs(parsed.query).get('v', [None])[0]
        elif parsed.path.startswith(('/embed/', '/shorts/', '/live/')):
            video_id = parsed.path.split('/')[2]
    elif host == 'youtu.be':
        video_id = parsed.path.strip('/').split('/')[0]
    if video_id:
        return 'https://www.youtube-nocookie.com/embed/%s?rel=0' % video_id
    if host == 'vimeo.com' and parsed.path.strip('/').split('/')[0].isdigit():
        return 'https://player.vimeo.com/video/%s' % parsed.path.strip('/').split('/')[0]
    return url.strip()


class EcoursesProject(models.Model):
    _inherit = 'ecourses.project'

    # ------------------------------------------------------------------
    # Demo režimas
    # ------------------------------------------------------------------
    demo_enabled = fields.Boolean(
        'Nemokama demo versija',
        help='Neapmokėję lankytojai (ir be registracijos) gali išbandyti dalį projekto. '
             'Mygtukas „Išbandyti nemokamai“ atsiranda aprašymo puslapyje.')
    demo_sections = fields.Char(
        'Demo: atviri skyriai',
        help='Skyrių numeriai, atviri demo versijoje, pvz. „1, 3“. Juos projektas gauna per '
             'window.ecourses.isOpen(n) – tinka vieno failo programoms (KET 3D, žaidimams), '
             'kurios moka užrakinti savo skyrius.')
    demo_open_paths = fields.Text(
        'Demo: atviri failai',
        help='Kelių failų projektams (pvz. Muzikos teorijos kursas): po vieną kelią eilutėje, '
             'galima su *, pvz.\nindex.html\nskyriai/01-*.html\nKiti HTML failai demo lankytojui '
             'rodo užrakto puslapį. CSS, JS ir paveikslėliai neužrakinami. Tuščia – atviri visi failai.')
    demo_app_supported = fields.Boolean(
        'Programa palaiko demo skyrius', compute='_compute_demo_app_supported',
        help='Ar rodomos versijos programa naudoja window.ecourses (isOpen / lock). Jei ne, '
             '„Demo: atviri skyriai“ nieko neužrakina.')
    demo_note = fields.Char(
        'Demo juostos tekstas', default='Demo versija',
        help='Rodoma viršutinėje juostoje, kai lankytojas naudoja demo versiją.')

    # ------------------------------------------------------------------
    # Kursų katalogas (/kursai)
    # ------------------------------------------------------------------
    catalog_enabled = fields.Boolean(
        'Rodyti kursų puslapyje', default=True,
        help='Paskelbtas projektas rodomas bendrame kursų puslapyje /kursai kaip „Interaktyvus kursas“.')
    card_image = fields.Image(
        'Kortelės paveikslėlis', max_width=1024, max_height=1024,
        help='Paveikslėlis kursų puslapio kortelėje. Tuščia – pirma aprašymo nuotrauka.')

    # ------------------------------------------------------------------
    # Aprašymo (pardavimo) puslapis
    # ------------------------------------------------------------------
    landing_enabled = fields.Boolean(
        'Rodyti aprašymo puslapį',
        help='Įsigijusiems (ir administratoriams) adresu /p/... atsidaro pats projektas. '
             'Kitiems – aprašymo puslapis su kaina, „Išbandyti nemokamai“ ir „Pirkti“.')
    landing_url = fields.Char(
        'Gražus adresas', copy=False,
        help='Papildomas trumpas adresas, pvz. /ket-3d. Veikia kaip /p/<trumpas adresas>. '
             'Jei svetainėje jau yra puslapis tokiu adresu, rodomas tas puslapis.')
    landing_headline = fields.Char('Antraštė', help='Didelė antraštė viršuje. Tuščia – projekto pavadinimas.')
    landing_promise = fields.Text('Trumpas pažadas', help='1–2 sakiniai po antrašte: ką žmogus gaus.')
    landing_benefits = fields.Text('Privalumai', help='Po vieną privalumą eilutėje.')
    landing_media_ids = fields.One2many('ecourses.project.media', 'project_id', 'Nuotraukos ir vaizdo įrašai')
    landing_faq_ids = fields.One2many('ecourses.project.faq', 'project_id', 'DUK')
    landing_cta_text = fields.Char('Pirkimo mygtuko tekstas', default='Pirkti pilną versiją')

    _sql_constraints = [
        ('landing_url_unique', 'unique(landing_url)', 'Toks gražus adresas jau naudojamas kitame projekte.'),
    ]

    @api.depends('current_version_id')
    def _compute_demo_app_supported(self):
        for project in self:
            entry = project.current_version_id.sudo()._get_file(project.current_version_id.entry_path) \
                if project.current_version_id.entry_path else False
            raw = entry._raw() if entry else b''
            project.demo_app_supported = b'ecourses.lock' in raw or b'ecourses.isOpen' in raw or b'E.lock(' in raw

    @api.depends('slug', 'landing_url')
    def _compute_website_url(self):
        for project in self:
            project.website_url = project.landing_url or ('/p/%s' % project.slug if project.slug else False)

    @api.onchange('landing_url')
    def _onchange_landing_url(self):
        if self.landing_url:
            url = self.landing_url.strip().lower()
            if not url.startswith('/'):
                url = '/' + url
            self.landing_url = url

    @api.constrains('landing_url')
    def _check_landing_url(self):
        for project in self:
            url = project.landing_url
            if not url:
                continue
            if not LANDING_URL_RE.match(url):
                raise ValidationError(_(
                    'Gražus adresas „%s“ netinka: jis turi būti vieno žodžio, pvz. /ket-3d '
                    '(mažosios lotyniškos raidės, skaičiai, brūkšneliai).', url))
            if url in RESERVED_URLS:
                raise ValidationError(_('Adresas „%s“ rezervuotas svetainės. Pasirinkite kitą.', url))

    @api.constrains('demo_sections')
    def _check_demo_sections(self):
        for project in self:
            if project.demo_sections and not re.fullmatch(r'[\d\s,;]*', project.demo_sections):
                raise ValidationError(_('Demo skyrius nurodykite numeriais, pvz. „1, 3“.'))

    # ------------------------------------------------------------------
    # Pagalbinės
    # ------------------------------------------------------------------

    def _demo_section_list(self):
        self.ensure_one()
        return sorted({int(n) for n in re.findall(r'\d+', self.demo_sections or '')})

    def _demo_path_open(self, path):
        """Ar failas atviras demo lankytojui (tikrinami tik HTML failai)."""
        self.ensure_one()
        if not path.lower().endswith(('.html', '.htm')):
            return True
        patterns = [p.strip().lstrip('/') for p in (self.demo_open_paths or '').splitlines() if p.strip()]
        if not patterns:
            return True
        entry = self.current_version_id.entry_path
        return path == entry or any(fnmatch.fnmatchcase(path, p) for p in patterns)

    def _can_demo(self):
        self.ensure_one()
        return self.is_paid and self.demo_enabled and bool(self.current_version_id)

    def _benefit_list(self):
        self.ensure_one()
        return [line.strip(' -•*\t') for line in (self.landing_benefits or '').splitlines() if line.strip(' -•*\t')]


class EcoursesProjectMedia(models.Model):
    _name = 'ecourses.project.media'
    _description = 'Projekto aprašymo nuotrauka ar vaizdo įrašas'
    _order = 'sequence, id'

    project_id = fields.Many2one('ecourses.project', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char('Užrašas')
    image = fields.Image('Nuotrauka', max_width=1920, max_height=1920)
    video_url = fields.Char('Vaizdo įrašo nuoroda', help='YouTube ar Vimeo nuoroda.')
    embed_url = fields.Char(compute='_compute_embed_url')

    @api.depends('video_url')
    def _compute_embed_url(self):
        for media in self:
            media.embed_url = video_embed_url(media.video_url)

    @api.constrains('image', 'video_url')
    def _check_content(self):
        for media in self:
            if not media.image and not media.video_url:
                raise ValidationError(_('Įkelkite nuotrauką arba įrašykite vaizdo įrašo nuorodą.'))


class EcoursesProjectFaq(models.Model):
    _name = 'ecourses.project.faq'
    _description = 'Projekto DUK'
    _order = 'sequence, id'

    project_id = fields.Many2one('ecourses.project', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    name = fields.Char('Klausimas', required=True)
    answer = fields.Text('Atsakymas', required=True)
