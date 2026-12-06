{
    'name': 'Projektai (ecourses.lt)',
    'summary': 'Interaktyvūs projektai iš ZIP failų: versijos, blokas svetainės puslapiuose, mokama prieiga',
    'description': """
Projektas – tai interaktyvus HTML turinys (pvz. KET 3D kursas, Muzikos teorijos kursas),
įkeliamas ZIP arba HTML failu. Kiekvienas įkėlimas tampa nauja versija, senesnes galima grąžinti.

* Atskiras adresas: /p/<trumpas-adresas>
* Blokas „Projektas“ svetainės redaktoriuje – įdedamas į bet kurį puslapį
* Mokami projektai: susiejami su produktu, apmokama per Odoo krepšelį ir mokėjimo tiekėją (Stripe, Paysera ar kt.)
* Prisijungusių naudotojų progreso saugojimas (API /p/<adresas>/api/state)
* Nemokama demo versija (atviri skyriai ar failai), aprašymo (pardavimo) puslapis su DUK ir gražiu adresu
* Bendras kursų puslapis /kursai (video kursai ir interaktyvūs) ir „Mano kursai“ (/my/kursai)
* Perkėlimas iš senojo modulio „mokausi“
""",
    'version': '18.0.1.1.0',
    'category': 'Website',
    'author': 'ecourses.lt',
    'license': 'LGPL-3',
    'depends': ['website', 'website_sale'],
    'data': [
        'security/ir.model.access.csv',
        'views/ecourses_project_views.xml',
        'views/templates.xml',
        'views/catalog_templates.xml',
        'views/snippets.xml',
        'data/actions.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'ecourses_projektai/static/src/snippets/s_ecourses_project/000.js',
            'ecourses_projektai/static/src/snippets/s_ecourses_project/000.scss',
        ],
        'web.assets_tests': [
            'ecourses_projektai/static/tests/tours/*.js',
        ],
        'website.assets_wysiwyg': [
            'ecourses_projektai/static/src/snippets/s_ecourses_project/options.js',
        ],
    },
    'application': True,
    'installable': True,
}
