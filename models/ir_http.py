from odoo import models
from odoo.http import request


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _serve_fallback(cls):
        """Projekto gražus adresas (pvz. /ket-3d) – kai tokio svetainės puslapio nėra."""
        response = super()._serve_fallback()
        if response or not getattr(request, 'is_frontend', False):
            return response
        path = request.httprequest.path.rstrip('/') or '/'
        if path.count('/') != 1 or len(path) < 2:
            return response
        project = request.env['ecourses.project'].sudo().search([('landing_url', '=', path)], limit=1)
        if not project or not project._is_visible(request.env.user):
            return response
        from odoo.addons.ecourses_projektai.controllers.main import EcoursesProjects
        response = EcoursesProjects()._render_project(project)
        if hasattr(response, 'flatten'):
            response.flatten()
        return response
