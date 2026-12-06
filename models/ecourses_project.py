import base64
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
MANAGER_GROUP = 'website.group_website_designer'


class EcoursesProject(models.Model):
    _name = 'ecourses.project'
    _inherit = ['website.published.mixin']
    _description = 'Projektas'
    _order = 'sequence, name, id'

    name = fields.Char('Pavadinimas', required=True)
    slug = fields.Char(
        'Trumpas adresas', required=True, copy=False,
        help='Projektas bus rodomas adresu /p/<trumpas adresas>. '
             'Tik mažosios lotyniškos raidės, skaičiai ir brūkšneliai, pvz. ket-3d.')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    is_published = fields.Boolean(
        'Paskelbtas', default=False, copy=False, index=True,
        help='Nepaskelbtą projektą mato tik svetainės administratoriai. Paskelbti galima čia '
             'arba svetainėje, viršutinėje juostoje esančiu jungikliu „Unpublished / Published“.')
    description = fields.Text(
        'Trumpas aprašymas', help='Rodomas pirkimo puslapyje tiems, kurie projekto dar neįsigijo.')
    show_website_layout = fields.Boolean(
        'Rodyti su svetainės meniu', default=True,
        help='Įjungta: adresu /p/... projektas rodomas svetainės rėmelyje (su viršutiniu meniu). '
             'Išjungta: projektas atidaromas per visą langą.')

    version_ids = fields.One2many('ecourses.project.version', 'project_id', 'Versijos')
    version_count = fields.Integer('Versijų', compute='_compute_counts')
    current_version_id = fields.Many2one(
        'ecourses.project.version', 'Rodoma versija', copy=False, readonly=True,
        domain="[('project_id', '=', id)]")

    is_paid = fields.Boolean(
        'Mokamas', help='Turinį mato tik nupirkę susietą produktą arba įrašyti į „Prieiga be pirkimo“.')
    product_id = fields.Many2one(
        'product.product', 'Produktas',
        domain="[('sale_ok', '=', True)]",
        help='Produktas, kurį nupirkus atsiveria projektas. Rekomenduojama: tipas „Paslauga“, '
             'paskelbtas svetainėje, kaina su PVM.')
    price_display = fields.Float(related='product_id.lst_price', string='Kaina')
    access_partner_ids = fields.Many2many(
        'res.partner', 'ecourses_project_access_partner_rel', 'project_id', 'partner_id',
        string='Prieiga be pirkimo',
        help='Šie kontaktai (turintys svetainės paskyrą) mato mokamą projektą ir be pirkimo, '
             'pvz. šeimos nariai, testuotojai, dovanota prieiga.')

    progress_ids = fields.One2many('ecourses.project.progress', 'project_id', 'Progresas')
    progress_count = fields.Integer('Besimokančių', compute='_compute_counts')

    _sql_constraints = [
        ('slug_unique', 'unique(slug)', 'Toks trumpas adresas jau naudojamas kitame projekte.'),
    ]

    # ------------------------------------------------------------------
    # Compute / constraints
    # ------------------------------------------------------------------

    @api.depends('slug')
    def _compute_website_url(self):
        for project in self:
            project.website_url = '/p/%s' % project.slug if project.slug else False

    def _compute_counts(self):
        for project in self:
            project.version_count = len(project.version_ids)
            project.progress_count = len(project.progress_ids)

    @api.constrains('slug')
    def _check_slug(self):
        for project in self:
            if not SLUG_RE.match(project.slug or ''):
                raise ValidationError(_(
                    'Trumpas adresas „%s“ netinka: naudokite tik mažąsias lotyniškas raides, '
                    'skaičius ir brūkšnelius, pvz. ket-3d.', project.slug))

    @api.constrains('is_paid', 'product_id')
    def _check_product(self):
        for project in self:
            if project.is_paid and not project.product_id:
                raise ValidationError(_('Mokamam projektui „%s“ pasirinkite produktą.', project.name))

    @api.onchange('name')
    def _onchange_name(self):
        if self.name and not self.slug:
            self.slug = self.env['ir.http']._slugify(self.name)

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------

    @api.model
    def _is_manager(self, user=None):
        user = user or self.env.user
        return user.has_group(MANAGER_GROUP)

    def _has_access(self, user=None):
        """Ar naudotojas gali matyti projekto turinį."""
        self.ensure_one()
        user = user or self.env.user
        if self._is_manager(user):
            return True
        if not self.active or not self.is_published:
            return False
        if not self.is_paid:
            return True
        return self._is_owned_by(user)

    def _is_owned_by(self, user):
        """Ar naudotojas įsigijo mokamą projektą (arba jam suteikta prieiga be pirkimo)."""
        self.ensure_one()
        if user._is_public():
            return False
        project = self.sudo()
        partner = user.partner_id
        commercial = partner.commercial_partner_id
        if partner in project.access_partner_ids or commercial in project.access_partner_ids:
            return True
        if not project.product_id:
            return False
        return bool(self.env['sale.order.line'].sudo().search_count([
            ('product_id', '=', project.product_id.id),
            ('state', '=', 'sale'),
            ('order_partner_id', 'child_of', commercial.id),
        ], limit=1))

    def _is_visible(self, user=None):
        """Ar projektas apskritai egzistuoja šiam naudotojui (kitaip 404)."""
        self.ensure_one()
        return bool(self) and (self._is_manager(user) or (self.active and self.is_published))

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_open_website(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': self.website_url, 'target': 'new'}

    def action_new_version(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Nauja versija'),
            'res_model': 'ecourses.project.version',
            'view_mode': 'form',
            'target': 'current',
            'context': {'default_project_id': self.id},
        }

    def action_view_versions(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ecourses_projektai.action_ecourses_version')
        action['domain'] = [('project_id', '=', self.id)]
        action['context'] = {'default_project_id': self.id}
        return action

    def action_view_progress(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('ecourses_projektai.action_ecourses_progress')
        action['domain'] = [('project_id', '=', self.id)]
        return action

    # ------------------------------------------------------------------
    # Perkėlimas iš senojo modulio „mokausi“
    # ------------------------------------------------------------------

    MOKAUSI_REPLACEMENTS = [
        (b"'/mokausi/api/state'", b"'/p/mokausi/api/state'"),
        (b'"/mokausi/api/state"', b'"/p/mokausi/api/state"'),
        (b'/web/login?redirect=/mokausi', b'/web/login?redirect=/p/mokausi'),
    ]

    @api.model
    def action_import_mokausi(self):
        """Nukopijuoja „mokausi“ modulio versijas ir progresą į projektą /p/mokausi.

        Nieko netrina: senasis modulis lieka veikti, kol jo neišdiegsite.
        Kartojant importuojamos tik naujos versijos, progresas atnaujinamas.
        """
        if not self._is_manager():
            raise UserError(_('Tik svetainės administratorius gali perkelti duomenis.'))
        if 'mokausi.version' not in self.env:
            raise UserError(_('Modulis „mokausi“ neįdiegtas, nėra ko perkelti.'))

        project = self.with_context(active_test=False).search([('slug', '=', 'mokausi')], limit=1)
        if not project:
            # Senasis /mokausi buvo viešas, todėl perkeltas projektas iškart paskelbiamas.
            project = self.create({'name': 'Mokausi kartu', 'slug': 'mokausi', 'is_published': True})

        Version = self.env['ecourses.project.version']
        old_versions = self.env['mokausi.version'].search([], order='create_date asc, id asc')
        current = None
        created = 0
        for old in old_versions:
            ref = 'mokausi.version,%s' % old.id
            version = Version.search([('source_ref', '=', ref)], limit=1)
            if not version:
                html = old._raw_html()
                for src, dst in self.MOKAUSI_REPLACEMENTS:
                    html = html.replace(src, dst)
                version = Version.with_context(ecourses_no_auto_current=True).create({
                    'project_id': project.id,
                    'name': old.name,
                    'notes': old.notes,
                    'upload_file': base64.b64encode(html),
                    'upload_filename': 'index.html',
                    'source_ref': ref,
                })
                created += 1
            if old.is_current:
                current = version
        current = current or project.version_ids[:1]
        if current:
            current.action_make_current()

        Progress = self.env['ecourses.project.progress']
        moved = 0
        for old in self.env['mokausi.progress'].search([]):
            vals = {'points': old.points, 'data': old.data}
            rec = Progress.search([('project_id', '=', project.id), ('user_id', '=', old.user_id.id)], limit=1)
            if rec:
                rec.write(vals)
            else:
                Progress.create(dict(vals, project_id=project.id, user_id=old.user_id.id))
            moved += 1

        # Senasis adresas /mokausi po modulio išdiegimo nukreips į /p/mokausi.
        if 'website.rewrite' in self.env:
            Rewrite = self.env['website.rewrite'].sudo()
            if not Rewrite.search([('url_from', '=', '/mokausi')], limit=1):
                Rewrite.create({
                    'name': 'Mokausi → projektai',
                    'redirect_type': '301',
                    'url_from': '/mokausi',
                    'url_to': '/p/mokausi',
                })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Perkelta iš „mokausi“'),
                'message': _('Naujų versijų: %(v)s, progreso įrašų: %(p)s. Projektas: /p/mokausi',
                             v=created, p=moved),
                'type': 'success',
                'sticky': True,
                'next': {
                    'type': 'ir.actions.act_window',
                    'res_model': 'ecourses.project',
                    'res_id': project.id,
                    'views': [(False, 'form')],
                },
            },
        }
