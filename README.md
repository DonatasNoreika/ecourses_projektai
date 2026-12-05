# Projektai (ecourses.lt) – Odoo 18 modulis

Interaktyvūs projektai (pvz. KET 3D kursas, Muzikos teorijos kursas) įkeliami ZIP arba HTML failu,
rodomi atskiru adresu `/p/<trumpas-adresas>` arba bloku bet kuriame svetainės puslapyje.
Projektą galima padaryti mokamą: jis susiejamas su produktu ir apmokamas per įprastą Odoo krepšelį
bei mokėjimo tiekėją (Stripe dabar, Paysera ar kitas vėliau – modulio keisti nereikės).

Šis modulis pakeičia seną modulį `mokausi`.

## Įdiegimas (Windows, Odoo 18)
1. Nukopijuok visą katalogą `ecourses_projektai` į Odoo modulių katalogą (ten pat, kur buvo `mokausi`), pvz.
   `C:\Program Files\Odoo 18.0.20250707\server\odoo\addons\`
2. Perkrauk Odoo: Windows „Paslaugos“ (services.msc) → Odoo paslauga → Restart.
3. Odoo: Nustatymai → Aktyvuoti kūrėjo režimą.
4. Programos → „Atnaujinti programų sąrašą“ → nuimk filtrą „Programos“, ieškok „Projektai“ → Aktyvuoti.
   Modulis reikalauja `website_sale` (eCommerce); jei jis neįdiegtas, Odoo jį įdiegs kartu.

## Naujas projektas
Projektai → Naujas → pavadinimas, trumpas adresas (pvz. `ket-3d`) → Išsaugoti →
„Įkelti naują versiją“ → pasirink ZIP (arba vieną HTML failą) → Išsaugoti.

- ZIP gali turėti viską viename aplanke (pvz. `Muzikos teorijos kursas/index.html`) – aplankas praleidžiamas automatiškai.
- Pradinis failas – `index.html` (jei jo nėra, imamas vienintelis HTML failas).
- Santykinės nuorodos (`assets/teorija.css`, `skyriai/01-garsai.html`) veikia kaip kompiuteryje.
- Išorinės bibliotekos iš CDN (pvz. three.js) veikia.

## Paskelbimas
Naujas projektas **nepaskelbtas**: jį matote tik jūs (svetainės administratoriai), lankytojams `/p/...` rodo 404,
o blokas „Projektas“ jiems pasislepia. Paskelbti (ar vėl paslėpti) galima dviem būdais:
- svetainėje atidarius `/p/ket-3d` – viršutinėje juostoje jungiklis **Unpublished / Published** (kaip produktams ar tinklaraščio įrašams);
- projekto kortelėje – laukas „Paskelbtas“ arba mygtukas „Go to Website“ viršuje.

Iš „mokausi“ perkeltas projektas paskelbiamas iškart, nes senas `/mokausi` buvo viešas.

## Versijos
Kiekvienas įkėlimas – nauja versija, ji iškart rodoma svetainėje. Senos lieka:
projekto kortelėje skirtukas „Versijos“ → „Peržiūrėti“ (atidaro tą versiją tik administratoriui) arba
„Rodyti svetainėje“ (grąžina ją visiems).

## Įdėjimas į svetainę
1. **Atskiru adresu** – `/p/ket-3d`. Į meniu: Svetainė → Redaguoti meniu → nauja nuoroda.
   Jei projekto kortelėje išjungsi „Rodyti su svetainės meniu“, projektas atsidarys per visą langą.
2. **Bloku** – svetainės redaktoriuje (Redaguoti) → Blokai → „Content“ → **„Projektas“**.
   Nutempk į puslapį, dešinėje pasirink projektą ir aukštį, išsaugok. Galima pasirinkti ir dar nepaskelbtą projektą: lankytojai bloką pamatys tik jį paskelbus.
3. **Embed Code** bloku: `<iframe src="/p/ket-3d/embed" style="width:100%;height:80vh;border:0" allowfullscreen></iframe>`

## Mokami projektai
1. Sukurk produktą (Pardavimai → Produktai): tipas „Paslauga“, kaina, „Galima parduoti“, paskelbtas svetainėje.
   Tą patį galima padaryti tiesiai iš projekto kortelės lauke „Produktas“ → „Sukurti ir redaguoti“.
2. Projekto kortelėje pažymėk „Mokamas“ ir pasirink produktą.
3. Neapmokėjęs lankytojas mato pirkimo kortelę (pavadinimas, aprašymas, kaina, mygtukas „Pirkti“).
   Mygtukas įdeda produktą į krepšelį, toliau – įprastas Odoo apmokėjimas (Stripe).
   Kai svetainėje paskyra privaloma (Svetainė → Nustatymai → Klientų paskyros: Privaloma), neprisijungęs
   lankytojas prekę į krepšelį deda iškart, o paskyrą susikuria prieš apmokėjimą (su moduliu
   `ecourses_checkout` – viena trumpa forma). Jei leidžiamas pirkimas be paskyros, mygtukas vadinasi
   „Prisijungti ir pirkti“ ir pirmiausia prašo prisijungti, kad pirkinys būtų susietas su paskyra.
4. Kai užsakymas patvirtinamas (Stripe tai padaro automatiškai po sėkmingo mokėjimo), turinys atsiveria.
5. Skirtukas „Prieiga be pirkimo“ – kontaktai, kurie mato mokamą projektą nemokamai (šeima, testuotojai).

Mokėjimo tiekėjo keitimas (pvz. į Paysera) daromas Odoo nustatymuose (Svetainė → Konfigūracija →
Mokėjimo tiekėjai), šio modulio liesti nereikia.

## Progreso saugojimas
Projekto HTML gali saugoti prisijungusio naudotojo progresą Odoo:
```js
fetch('/p/ket-3d/api/state', {method: 'POST', credentials: 'same-origin',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({jsonrpc: '2.0', method: 'call', params: {state: {pts: 10, ...}}})})
```
Be `state` grąžinamas išsaugotas progresas. Atsakymas `{login: false}` reiškia, kad naudotojas neprisijungęs.
Progresą matysi: Projektai → Progresas.

## Perkėlimas iš „mokausi“
1. Kol `mokausi` dar įdiegtas: Projektai → „Perkelti iš „Mokausi““.
   Sukuriamas projektas `/p/mokausi` su visomis versijomis ir mokinių progresu. API adresai HTML faile
   pakeičiami automatiškai. Sukuriamas ir nukreipimas `/mokausi` → `/p/mokausi`.
2. Patikrink `/p/mokausi`.
3. Programos → Mokausi → Išdiegti. Po to senas adresas `/mokausi` automatiškai ves į naują.
4. Naujas `mokausi` HTML versijas toliau kelk kaip įprastą projekto versiją. Jei HTML vis dar kreipiasi į
   `/mokausi/api/state`, pakeisk į `/p/mokausi/api/state`.

## Testai
`odoo-bin -d <testinė_db> -u ecourses_projektai --test-tags /ecourses_projektai --stop-after-init`
