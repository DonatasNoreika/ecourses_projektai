from odoo import fields, models


class EcoursesProjectProgress(models.Model):
    _name = 'ecourses.project.progress'
    _description = 'Mokymosi progresas'
    _rec_name = 'user_id'
    _order = 'write_date desc'

    project_id = fields.Many2one('ecourses.project', 'Projektas', required=True, ondelete='cascade', index=True)
    user_id = fields.Many2one('res.users', 'Naudotojas', required=True, ondelete='cascade', index=True)
    points = fields.Integer('Taškai', readonly=True)
    data = fields.Text('Duomenys (JSON)', readonly=True)

    _sql_constraints = [
        ('project_user_unique', 'unique(project_id, user_id)',
         'Kiekvienas naudotojas turi vieną progreso įrašą projekte.'),
    ]
