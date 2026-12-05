import base64
import hashlib
import io
import logging
import mimetypes
import posixpath
import zipfile

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

MAX_FILES = 5000
MAX_TOTAL_BYTES = 500 * 1024 * 1024  # išskleisto ZIP dydis
SKIP_NAMES = {'.ds_store', 'thumbs.db', 'desktop.ini'}
HTML_EXT = ('.html', '.htm')

# Windows serveryje mimetypes modulis kartais grąžina neteisingus tipus (pvz. text/plain .js failams),
# todėl dažniausius nurodome patys.
MIMETYPES = {
    '.html': 'text/html', '.htm': 'text/html', '.css': 'text/css',
    '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json',
    '.map': 'application/json', '.txt': 'text/plain', '.xml': 'application/xml',
    '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
    '.gif': 'image/gif', '.webp': 'image/webp', '.avif': 'image/avif', '.ico': 'image/x-icon',
    '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.ogg': 'audio/ogg', '.m4a': 'audio/mp4',
    '.mp4': 'video/mp4', '.webm': 'video/webm',
    '.woff': 'font/woff', '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.otf': 'font/otf',
    '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.obj': 'text/plain',
    '.bin': 'application/octet-stream', '.wasm': 'application/wasm', '.pdf': 'application/pdf',
}


def guess_mimetype(path):
    ext = posixpath.splitext(path.lower())[1]
    return MIMETYPES.get(ext) or mimetypes.guess_type(path)[0] or 'application/octet-stream'


def _looks_like_html(data):
    head = data[:2000].lstrip(b'\xef\xbb\xbf \t\r\n').lower()
    return head.startswith(b'<!doctype html') or head.startswith(b'<html')


class EcoursesProjectVersion(models.Model):
    _name = 'ecourses.project.version'
    _description = 'Projekto versija'
    _order = 'create_date desc, id desc'

    project_id = fields.Many2one('ecourses.project', 'Projektas', required=True, ondelete='cascade', index=True)
    name = fields.Char('Pavadinimas', required=True, default='Nauja versija')
    notes = fields.Text('Kas pasikeitė')
    upload_file = fields.Binary(
        'ZIP arba HTML failas', required=True, attachment=True,
        help='ZIP archyvas su visu projektu (index.html + kiti failai) arba vienas HTML failas.')
    upload_filename = fields.Char('Failo pavadinimas')
    entry_path = fields.Char(
        'Pradinis failas', help='Failas, kuris atidaromas pirmiausia. Nustatomas automatiškai (index.html).')
    file_ids = fields.One2many('ecourses.project.file', 'version_id', 'Failai')
    file_count = fields.Integer('Failų', compute='_compute_stats', store=True)
    total_size = fields.Integer('Dydis, KB', compute='_compute_stats', store=True)
    is_current = fields.Boolean('Rodoma svetainėje', compute='_compute_is_current')
    source_ref = fields.Char('Šaltinis', copy=False, readonly=True, index=True)

    @api.depends('file_ids.size')
    def _compute_stats(self):
        for version in self:
            version.file_count = len(version.file_ids)
            version.total_size = round(sum(version.file_ids.mapped('size')) / 1024)

    @api.depends('project_id.current_version_id')
    def _compute_is_current(self):
        for version in self:
            version.is_current = bool(version.id) and version.project_id.current_version_id == version

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        versions = super().create(vals_list)
        for version in versions:
            version._extract_upload()
        if not self.env.context.get('ecourses_no_auto_current'):
            # Naujausia įkelta kiekvieno projekto versija iškart rodoma svetainėje.
            for project in versions.project_id:
                versions.filtered(lambda v: v.project_id == project)[-1:].action_make_current()
        return versions

    def write(self, vals):
        res = super().write(vals)
        if 'upload_file' in vals:
            for version in self:
                version._extract_upload()
        if 'entry_path' in vals:
            self._check_entry_path()
        return res

    def unlink(self):
        for version in self:
            if version.is_current and len(version.project_id.version_ids) > 1:
                raise ValidationError(_(
                    'Versija „%s“ šiuo metu rodoma svetainėje. Pirma parodykite kitą versiją.', version.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Išskleidimas
    # ------------------------------------------------------------------

    def _extract_upload(self):
        self.ensure_one()
        data = base64.b64decode(self.with_context(bin_size=False).upload_file or b'')
        if not data:
            raise ValidationError(_('Įkelkite ZIP arba HTML failą.'))
        filename = (self.upload_filename or '').lower()
        if zipfile.is_zipfile(io.BytesIO(data)) and not filename.endswith(HTML_EXT):
            files = self._read_zip(data)
        elif filename.endswith(HTML_EXT) or _looks_like_html(data):
            files = {'index.html': data}
        else:
            raise ValidationError(_('Failas „%s“ nėra nei ZIP archyvas, nei HTML puslapis.', self.upload_filename or ''))

        entry = self._detect_entry(files)
        self.file_ids.unlink()
        self.env['ecourses.project.file'].create([{
            'version_id': self.id,
            'path': path,
            'datas': base64.b64encode(content),
            'mimetype': guess_mimetype(path),
            'size': len(content),
            'checksum': hashlib.sha1(content).hexdigest(),
        } for path, content in sorted(files.items())])
        super(EcoursesProjectVersion, self).write({'entry_path': entry})

    @staticmethod
    def _zip_member_name(info):
        name = info.filename
        if not info.flag_bits & 0x800:
            # Senesni archyvatoriai (pvz. Windows „Siųsti į → suglaudintą aplanką“) vardų nekoduoja UTF-8.
            raw = name.encode('cp437', errors='replace')
            for encoding in ('utf-8', 'cp775', 'cp1257'):
                try:
                    name = raw.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
        return name

    def _read_zip(self, data):
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValidationError(_('ZIP archyvas sugadintas.'))
        files = {}
        total = 0
        with archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                name = self._zip_member_name(info).replace('\\', '/')
                parts = [p for p in name.split('/') if p not in ('', '.')]
                if not parts or '..' in parts or name.startswith('/') or ':' in parts[0]:
                    raise ValidationError(_('ZIP archyve yra netinkamas kelias: %s', name))
                if '__MACOSX' in parts or parts[-1].lower() in SKIP_NAMES or parts[-1].startswith('._'):
                    continue
                total += info.file_size
                if total > MAX_TOTAL_BYTES:
                    raise ValidationError(_('Išskleistas projektas per didelis (daugiau nei %s MB).', MAX_TOTAL_BYTES // 1024 // 1024))
                files['/'.join(parts)] = archive.read(info)
                if len(files) > MAX_FILES:
                    raise ValidationError(_('ZIP archyve per daug failų (daugiau nei %s).', MAX_FILES))
        if not files:
            raise ValidationError(_('ZIP archyvas tuščias.'))

        # Jei viskas sudėta į vieną aplanką (pvz. „Muzikos kursas/index.html“), tą aplanką praleidžiame.
        while True:
            tops = {path.split('/', 1)[0] for path in files}
            if len(tops) == 1 and all('/' in path for path in files):
                files = {path.split('/', 1)[1]: content for path, content in files.items()}
            else:
                break
        return files

    def _detect_entry(self, files):
        html = [p for p in files if p.lower().endswith(HTML_EXT)]
        if not html:
            raise ValidationError(_('Projekte nėra nė vieno HTML failo (tikėtasi index.html).'))
        lower = {p.lower(): p for p in html}
        for candidate in ('index.html', 'index.htm'):
            if candidate in lower:
                return lower[candidate]
        root = [p for p in html if '/' not in p]
        if len(root) == 1:
            return root[0]
        return sorted(html, key=lambda p: (p.count('/'), len(p), p))[0]

    def _check_entry_path(self):
        for version in self:
            if version.entry_path and not version.file_ids.filtered(lambda f: f.path == version.entry_path):
                raise ValidationError(_('Failo „%s“ šioje versijoje nėra.', version.entry_path))

    def _get_file(self, path):
        self.ensure_one()
        return self.env['ecourses.project.file'].search(
            [('version_id', '=', self.id), ('path', '=', path)], limit=1)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_make_current(self):
        self.ensure_one()
        self.project_id.current_version_id = self
        return True

    def action_preview(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': '/p/%s/v/%s/%s' % (self.project_id.slug, self.id, self.entry_path or ''),
            'target': 'new',
        }


class EcoursesProjectFile(models.Model):
    _name = 'ecourses.project.file'
    _description = 'Projekto failas'
    _order = 'path'
    _rec_name = 'path'

    version_id = fields.Many2one('ecourses.project.version', 'Versija', required=True, ondelete='cascade', index=True)
    path = fields.Char('Kelias', required=True, index=True)
    datas = fields.Binary('Turinys', attachment=True)
    mimetype = fields.Char('Tipas')
    size = fields.Integer('Dydis, B')
    checksum = fields.Char('Kontrolinė suma')

    _sql_constraints = [
        ('path_unique', 'unique(version_id, path)', 'Versijoje negali būti dviejų failų tuo pačiu keliu.'),
    ]

    def _raw(self):
        self.ensure_one()
        data = self.with_context(bin_size=False).datas
        return base64.b64decode(data) if data else b''
