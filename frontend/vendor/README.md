# Bibliothèques servies par EducSN

Copies exactes des paquets npm officiels, servies depuis le site lui-même : aucun appel à un CDN
ni à Google (adresse IP des visiteurs non transmise, application utilisable hors ligne, CSP sans
domaine externe). Pour mettre à jour : `npm pack <paquet>@<version>`, recopier les mêmes fichiers.

| Dossier | Paquet npm | Licence |
| --- | --- | --- |
| `chartjs/` | `chart.js@4.4.1` (`dist/chart.umd.js`) | MIT |
| `fontawesome/` | `@fortawesome/fontawesome-free@6.4.0` (`css/all.min.css`, `webfonts/*.woff2`) | CC BY 4.0 / OFL / MIT |
| `fonts/` | `@fontsource/outfit@5.3.0`, `@fontsource/fraunces@5.3.0` (latin) | SIL OFL 1.1 |

`fontawesome/css/all.min.css` est identique octet pour octet au fichier du CDN utilisé jusqu'ici
(même empreinte SRI `sha384-iw3OoTErCYJJB9mCa8LNS2hbsQ7M3C0EpIsO/H5+EGAkPGc6rk+V8i04oW/K5xq0`).
