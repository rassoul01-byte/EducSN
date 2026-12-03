# 🇸🇳 EDUCSN — Plateforme SaaS de Gestion Scolaire Locale & Connectée

**EDUCSN** est une application web moderne, multi-tenant et entièrement intégrée dédiée à la gestion des établissements scolaires au Sénégal et en Afrique de l'Ouest. 

Elle offre une solution globale allant de l'inscription d'un établissement jusqu'à la génération officielle des bulletins scolaires au format A4, le suivi de la scolarité par Mobile Money (Wave, Orange Money), et un indicateur transparent du risque de décrochage scolaire.

---

## 🌟 Fonctionnalités Clés

### 🏫 1. Modèle SaaS & Multi-Tenant ("Inscrire mon école")
* **Inscription en ligne d'établissements** : Créez et activez votre école en quelques clics via un assistant pas-à-pas (plans *Freemium*, *Basic* ou *Premium*).
* **Isolation complète des données** : Architecture multi-tenant sécurisée par `school_id` et jetons d'accès JWT.
* **Tableau de bord Directeur** : Indicateurs en temps réel (effectifs, moyenne générale, taux de présence, taux de recouvrement financier).

### 📄 2. Bulletin Scolaire Officiel du Sénégal (Impression A4)
* **Conformité officielle** : Respecte scrupuleusement la mise en page officielle du Ministère de l'Éducation Nationale du Sénégal (République du Sénégal, IA, IEF).
* **Impression parfaite A4 (`window.print()`)** : Optimisée par des règles CSS `@media print` strictes (tenant exactement sur **1 seule page A4 portrait**, masquant intégralement la navigation et les boutons applicatifs).
* **Calculs 100% automatiques** : Calcul dynamique des moyennes par matière, de la moyenne générale, du classement et des appréciations.

### 📈 3. Indicateur de risque de décrochage
* **Score sur 100, règle fixe et transparente** (pas d'intelligence artificielle) : absences non justifiées 40 %, moyenne de la période 35 %, frais échus impayés 15 %, antécédent disciplinaire 10 %. Les poids et seuils sont dans `backend/services/risk.py` et affichés à l'écran (« Comment le score est calculé »).
* **Alertes en temps réel** : Permet au Directeur de déclencher un SMS d'alerte immédiat à l'attention des parents.

### 💳 4. Encaissement Mobile Money & Comptabilité Caisse
* **Paiements distants** : Paiement de la scolarité par Mobile Money (Wave & Orange Money), en ligne via PayDunya ou confirmé par le comptable.
* **Gestion au guichet** : Portail Caissier/Comptable pour l'enregistrement des paiements en espèces (Cash) et la gestion des reliquats.

### 📱 5. Espaces Dédiés par Rôle
* **Directeur** : Supervision globale, gestion des classes, élèves, et relances.
* **Enseignant** : Appel numérique (Présences) et saisie des notes par classe.
* **Comptable** : Encaissement des scolarités au guichet et suivi des impayés.
* **Parent** : Consultation des notes, suivi des absences, boîte SMS et paiement en ligne.
* **Élève** : Consultation de l'emploi du temps hebdomadaire, du carnet de devoirs et des résultats.

---

## 🛠️ Architecture & Technologies

* **Frontend** : HTML5 Semantic, CSS3 Vanilla (Glassmorphism & animations fluides), JavaScript ES Modules.
* **Backend** : Python 3.12, FastAPI, SQLAlchemy, Pydantic, Alembic ; mots de passe bcrypt, sessions JWT révocables.
* **Base de données** : PostgreSQL (Supabase) en production, avec isolation par école dans la base ; SQLite possible en développement.
* **Hébergement** : Vercel (API en fonction serverless et site statique).

---

## 🚀 Installation & Lancement Rapide

### Prérequis
* Python 3.10+ & `pip`
* Navigateur Web moderne (Chrome, Firefox, Edge)

### 0. Configuration (obligatoire)
Copiez `backend/.env.example` vers `backend/.env` et renseignez au minimum `EDUCSN_SECRET_KEY`
(chaîne aléatoire longue) ainsi que `SUPERADMIN_EMAIL` / `SUPERADMIN_PASSWORD` (compte super-admin créé au démarrage).
`backend/.env` ne doit jamais être commité. En production, définissez `EDUCSN_ENV=production` : l'API refuse alors de démarrer sans clé secrète.

### 1. Démarrage de l'application
Installez les dépendances une fois, puis lancez l'API et le site dans deux terminaux :
```bash
python -m venv venv
venv/bin/pip install -r backend/requirements.txt
```
```bash
cd backend && ../venv/bin/python -m uvicorn main:app --reload --port 8000
```
```bash
python -m http.server 3000 --directory frontend
```

Au démarrage, l'API applique les migrations de base de données (sans effacer les données existantes). Sous Windows, remplacez `venv/bin/` par `venv\Scripts\`.

### 2. Accès à la plateforme
* 🌐 **Application Web (Frontend)** : [http://localhost:3000](http://localhost:3000)
* ⚙️ **API REST (Backend)** : [http://localhost:8000](http://localhost:8000)
* 📖 **Documentation Swagger API** : [http://localhost:8000/docs](http://localhost:8000/docs)

### 3. Arrêt de l'application
Arrêtez chaque serveur avec `Ctrl+C` dans son terminal.

---

## 👥 Comptes utilisateurs

* **Directeur** : créé à l'inscription de l'établissement.
* **Comptables, enseignants, parents, élèves** : créés par le directeur depuis **Équipe & Comptes**. Aucun mot de passe n'est choisi par le directeur : EducSN génère un **code d'activation à usage unique** (valable 7 jours) à transmettre à la personne (message prêt à copier ou à envoyer par WhatsApp).
* **Activation** : la personne clique sur « Activer mon compte », saisit son identifiant (email **ou** numéro de téléphone), le code, puis choisit son mot de passe.
* **Mot de passe oublié** : le directeur génère un nouveau code depuis Équipe & Comptes.
* Un seul compte parent couvre tous ses enfants inscrits avec le même numéro.
* Chacun peut changer son mot de passe (bouton dans la barre latérale).

---

## 🗓️ Emploi du temps, devoirs & affectations

* **Affectations** (*Emploi du temps* côté direction) : chaque matière d'une classe est confiée à un enseignant. Un enseignant **ne voit que ses classes** (élèves, appel, classement, bulletins) et **ne note que ses matières** ; sans affectation, il ne voit rien.
* **Emploi du temps** : créneaux hebdomadaires (jour, heures, matière, salle) ; l'enseignant de la matière est rattaché automatiquement et les chevauchements (même classe ou même enseignant) sont refusés.
* **Devoirs** (cahier de textes) : l'enseignant publie les devoirs de ses classes ; élèves et parents les voient avec l'emploi du temps de leur classe.

---

## 📜 Notes & bulletins

* **Saisie** (enseignant) : matière, période (Trimestre 1-3, Semestre 1-2), type d'évaluation (**devoir** ou **composition**) et coefficient.
* **Calcul** (`backend/services/grading.py`) : moyenne de la matière = (moyenne des devoirs + composition) / 2, moyenne générale pondérée par les coefficients, rang dans la classe avec ex æquo, mention et décision du conseil.
* **Bulletins** (directeur, menu *Bulletins*) : en-tête de l'établissement (IA, IEF, devise…), aperçu PDF provisoire, puis **publication** par classe et par période.
* **Archivage** : chaque bulletin publié est un instantané immuable des données, avec une empreinte SHA-256 imprimée sur le PDF. Une note modifiée ensuite ne change pas le bulletin archivé ; republier crée une nouvelle version. Les parents sont prévenus et téléchargent le PDF depuis leur espace.

---

## 💰 Scolarité & caisse

* **Grilles de frais** (menu *Caisse & Frais*, modifiables par le directeur) : inscription, mensualité, nombre de mois, premier mois et jour limite. Une grille par défaut pour l'établissement, et une grille spécifique par classe si besoin. Sans grille, une scolarité annuelle de `EDUCSN_TUITION_AMOUNT` s'applique.
* **Échéancier** calculé pour chaque élève à partir de sa grille ; les paiements confirmés couvrent les échéances de la plus ancienne à la plus récente. Une échéance passée non couverte est **en retard**.
* **Montants réels** : seuls les encaissements confirmés comptent (espèces au guichet, Mobile Money confirmé par l'école). Chaque encaissement reçoit un **reçu numéroté** (PDF) téléchargeable par l'école et par le parent.
* **Exports** CSV pour Excel (séparateur `;`, accents conservés) : soldes par élève et journal des encaissements.

---

## 📴 Appel sans connexion

L'enseignant peut faire l'appel sans réseau : la liste de ses classes est gardée sur le téléphone (noms et matricules uniquement), et chaque feuille est d'abord enregistrée sur place, puis envoyée d'un seul bloc dès que le réseau revient (`POST /api/attendance/sheet`). Un renvoi ne crée ni doublon ni seconde alerte au parent. La déconnexion volontaire efface ces données du téléphone, après avertissement s'il reste des appels non envoyés. Une feuille est acceptée jusqu'à 30 jours après la date de l'appel.

## 📲 Paiement en ligne (PayDunya)

Les parents paient la scolarité via **PayDunya** (Wave, Orange Money, Free Money, carte), sur la page de paiement sécurisée de PayDunya.

1. Créez un compte marchand sur [paydunya.com](https://paydunya.com), puis une application dans *Intégrez notre API* ; récupérez la clé principale, la clé privée et le token (d'abord en **mode test**).
2. Variables d'environnement (Vercel ou `backend/.env`) :
   * `PAYMENT_PROVIDER=paydunya`, `PAYDUNYA_MODE=test` (puis `live`)
   * `PAYDUNYA_MASTER_KEY`, `PAYDUNYA_PRIVATE_KEY`, `PAYDUNYA_TOKEN`
   * `PUBLIC_API_URL` et `PUBLIC_APP_URL` : l'adresse publique du site (ex. `https://educsn.vercel.app`)
   * `CRON_SECRET` : longue chaîne aléatoire (vérification quotidienne automatique, voir `vercel.json`)
3. Fonctionnement : le paiement est créé « en attente », le parent est redirigé vers PayDunya ; à la notification (`/api/v1/payments/webhooks/paydunya`) **et** à son retour sur le site, EducSN **revérifie le statut et le montant auprès de l'API PayDunya** avant de valider et d'émettre le reçu. Une notification rejouée n'est jamais comptée deux fois ; un montant différent reste « à vérifier ».
4. Filet de sécurité : bouton « Vérifier auprès de l'opérateur » dans *Caisse & Frais*, et vérification quotidienne (Vercel Cron).

Sans `PAYMENT_PROVIDER` (valeur `manual`), le directeur indique les numéros Wave et Orange Money de l'école dans *Caisse & Frais* ; les parents y envoient l'argent, enregistrent leur demande, et le comptable la confirme à réception des fonds. Sans numéro, les parents sont invités à régler au secrétariat. `PUBLIC_APP_URL` reste à renseigner dans tous les cas : c'est le lien envoyé aux parents par WhatsApp. En développement, `PAYMENT_PROVIDER=simulator` remplace PayDunya par une page de paiement simulée.

---

## 💬 Messages & SMS

* Chaque message (absence, note, paiement, bulletin, alerte…) est enregistré **en base** et visible dans l'espace du parent.
* Les messages importants (**absences, paiements, bulletins, alertes**) peuvent aussi partir **par SMS** via l'[API SMS Sénégal d'Orange](https://developer.orange.com/apis/sms-sn) : le directeur l'active pour son école (*SMS & Notifications*), et chaque parent peut refuser les SMS depuis son espace.
* Envoi : immédiatement après l'action (par lots de `SMS_BATCH_SIZE`), puis bouton « Envoyer les SMS en attente » et tâche quotidienne ; 3 tentatives, suivi envoyé / en attente / échec / refusé.
* Configuration : `SMS_PROVIDER=orange`, `ORANGE_SMS_AUTHORIZATION` (en-tête « Basic … » fourni par le portail Orange Developer) ou `ORANGE_SMS_CLIENT_ID` + `ORANGE_SMS_CLIENT_SECRET`, `ORANGE_SMS_SENDER_NAME` (nom d'expéditeur de 11 caractères maximum, **à faire valider par Orange**). En développement : `SMS_PROVIDER=simulator`.
* WhatsApp : liens `wa.me` prêts à envoyer depuis le téléphone de l'école (l'API WhatsApp Business de Meta demande une vérification d'entreprise et des modèles de messages approuvés).

---

## 🧾 Abonnements EducSN

* **Un seul catalogue** : prix, limites d'élèves et contenu des forfaits sont définis dans `backend/services/plans.py` et servis par `GET /api/plans` (page d'accueil, inscription, « Mon abonnement », console).
* **Essai gratuit** : un forfait payant démarre par 30 jours d'essai ; Freemium n'expire jamais.
* **Paiement** : le directeur paie 1, 3, 6 ou 12 mois par Wave ou Orange Money depuis « Mon abonnement » (montant calculé par le serveur) ; EducSN confirme la réception dans la console, et la période s'ajoute à la fin de la période en cours.
* **Expiration automatique** : à l'échéance, 7 jours de grâce avec bandeau d'alerte, puis **lecture seule** pour le personnel (consultation possible, plus de saisie) jusqu'au renouvellement. Les parents et élèves ne sont pas bloqués.
* **Relances** : tâche quotidienne `/api/cron/subscriptions` (Vercel Cron, `CRON_SECRET`) : rappels au directeur à J-7, J-3, J-1, à l'expiration et au passage en lecture seule (une seule fois chacun), alerte à EducSN.

---

## 🧭 Navigation

* Chaque écran a sa propre adresse (`#/tableau-de-bord`, `#/eleves/12`, `#/caisse`…) : les boutons Précédent / Suivant du navigateur fonctionnent, un rafraîchissement garde l'écran affiché et un lien peut être partagé ou ouvert dans un nouvel onglet.
* Un lien ouvert sans être connecté demande d'abord la connexion, puis ouvre l'écran demandé (s'il est autorisé pour ce rôle).
* Les routes sont définies à un seul endroit (`ROUTES` dans `frontend/app.js`) ; adresses en `#/` : aucune configuration serveur nécessaire.

---

## 💸 Paiements Wave / Orange Money directs

Sans agrégateur ni API d'opérateur, l'argent arrive directement sur un téléphone :

* **Abonnements EducSN** : le directeur choisit forfait, durée et opérateur ; l'écran affiche **vos** numéros (`SAAS_WAVE_PHONE`, `SAAS_OM_PHONE`) et le montant exact. Il envoie l'argent, puis recopie l'**ID de transaction** du SMS de confirmation. Dans la console, la file « Paiements à vérifier » montre cet ID : vous le comparez au SMS reçu sur votre téléphone, puis *Confirmer* prolonge l'abonnement et prévient le directeur.
* **Frais de scolarité** : chaque école indique ses propres numéros (Caisse & Frais, directeur seulement). Le parent paie sur le numéro de l'école puis déclare l'ID du SMS ; le comptable ou le directeur compare avec le SMS reçu et confirme : le reçu PDF part au parent.
* **Garde-fous** : un ID de transaction ne sert qu'une fois (toutes écoles confondues) ; rien n'est jamais marqué payé sans la validation du destinataire ; les montants des abonnements viennent du catalogue, jamais de la saisie.
* Si un agrégateur est configuré plus tard (`PAYMENT_PROVIDER=paydunya`), les parents passent par sa page de paiement et la confirmation redevient automatique.

**Supprimer une école** (école de démonstration, de test, ou partie) : console → ligne de l'école → icône corbeille, puis taper le nom exact. Tout ce qui appartient à l'école est effacé définitivement ; seule une trace sans donnée personnelle reste dans l'historique de la plateforme.

## 🎨 Design system

* **Identité « école sénégalaise »** : sable et latérite, vert du drapeau (`--accent-color`), jaune soleil (`--sun-color`), bande tricolore (`--flag-band`) ; titres en *Fraunces*, texte en *Outfit*. Thème sombre « nuit de Dakar ».
* **Photo de fond** `frontend/assets/illustrations/ecole-senegal.webp` (et `.jpg` pour les anciens navigateurs) : des élèves devant le portail d'une école primaire publique. Elle sert de fond à la page d'accueil et aux pages de connexion, d'activation et d'inscription (à côté du formulaire sur ordinateur, au-dessus sur téléphone). Pour la changer, remplacez les deux fichiers en gardant leurs noms.

* **Jetons** (`:root` de `frontend/style.css`, thème clair et sombre) : couleurs, tailles de texte (`--fs-xs` à `--fs-xl`), rayons, ombres, teintes d'état.
* **Composants** : `form-label`, `form-row`, `progress-track`, `empty-cell`, `meta-row`, en plus des cartes, tableaux et boutons existants.
* **Utilitaires** (`u-*`) : alignement, couleurs de texte, tailles, graisses, marges, espacements, flex. Ils remplacent les styles inline à l'identique.
* **Règle** : pas de nouveau `style="..."` sauf valeur calculée (largeur d'une barre, couleur d'un statut). La CI vérifie que leur nombre ne fait que baisser (`npm run check:styles`).

---

## ♿ Accessibilité

* Audit [axe-core](https://github.com/dequelabs/axe-core) (WCAG 2.1 A et AA) : aucune violation sur les écrans publics, directeur, parent, enseignant et console, en largeur ordinateur et mobile.
* **Contrastes** : couleurs de texte d'au moins 4,5:1 (gris, vert, orange, rouge, bleu d'information), texte sur fond accentué via `--on-accent` (blanc en clair, foncé en sombre).
* **Clavier** : lien « Aller au contenu », focus visible partout, focus placé sur le titre de l'écran après chaque navigation, éléments cliquables utilisables avec Entrée / Espace, tableaux défilants accessibles au clavier.
* **Fenêtres** : focus à l'intérieur, Tab y reste, Échap ferme, le focus revient sur le bouton d'ouverture.
* **Lecteurs d'écran** : champs reliés à leur libellé, page courante indiquée dans le menu (`aria-current`), état des boutons bascule (présent / absent, moyen de paiement), messages et chargements annoncés.
* Ces règles sont appliquées à tous les écrans par `frontend/a11y.js` ; les animations sont réduites si le système le demande.

---

## 🚦 États des écrans

* **Chargement** : même indicateur sur tous les écrans ; au-delà de 8 secondes, il signale une connexion lente.
* **Erreurs** : chaque appel à l'API renvoie une erreur typée (hors ligne, lecture seule, accès refusé, introuvable, serveur). Un écran qui ne charge pas affiche une carte adaptée avec « Réessayer » ; les détails techniques ne sont jamais montrés.
* **Actions** : un échec affiche la raison donnée par le serveur dans un message non bloquant (au lieu d'une fenêtre alert), lu immédiatement par les lecteurs d'écran.
* **Vides** : une nouvelle école voit ses trois premiers pas ; un chiffre sans donnée s'affiche « — » (jamais un faux 0 ni une fausse tendance) ; une section qui n'a pas pu charger dit « indisponible », pas « aucun ».
* **Connexion** : perte et retour de la connexion signalés ; l'écran en échec se recharge au retour.
* Composants : `frontend/ui_states.js` (`loadingHtml`, `emptyHtml`, `errorHtml`, `notifyError`).

---

## 📱 Mobile et application installable

* **Installable** sur l'écran d'accueil (Android, ordinateur ; iOS via « Ajouter à l'écran d'accueil ») : manifeste, icônes (dont icône adaptative), raccourcis Tableau de bord / Caisse / Faire l'appel, bouton « Installer l'application » quand le navigateur le propose.
* **Hors ligne** : le service worker (`frontend/sw.js`) garde l'application elle-même, pour qu'elle s'ouvre même sans réseau ; **l'API n'est jamais mise en cache** (données des élèves et des paiements toujours à jour, rien ne reste sur le téléphone). Sans réseau, les écrans affichent « Pas de connexion ».
* Code de l'application : réseau d'abord (une nouvelle version est prise dès qu'on est en ligne), copie locale seulement en cas de coupure. Règles vérifiées par `npm run test:sw` (CI).
* **Petits écrans** (360 px) : plus aucun contenu coupé (fiche élève, graphiques), tableaux larges défilants, cases à cocher agrandies, barre du bas qui évite l'encoche.

---

## 🔐 Sécurité

* **Authentification** sur toutes les routes, rôles vérifiés côté serveur, données isolées par établissement.
* **Sessions** : jeton d'accès d'1 h renouvelé automatiquement (jeton de renouvellement de 14 jours). Changer son mot de passe, réactiver son compte par code ou être désactivé **révoque toutes les sessions** ouvertes. Le jeton d'accès reste **en mémoire** (jamais écrit sur l'appareil) ; le jeton de renouvellement est dans un cookie `HttpOnly` illisible par les scripts.
* **Console EducSN (super-admin) en double authentification** : mot de passe **et** code à 6 chiffres d'une application d'authentification (TOTP, chaque code ne sert qu'une fois). En production, la console reste fermée tant que `SUPERADMIN_TOTP_SECRET` n'est pas défini : générez-le avec `python tools/new_totp_secret.py votre@email`, ajoutez-le dans Vercel et dans votre application d'authentification. Le directeur est prévenu par message chaque fois que la console lui émet un code d'activation.
* **Anti force brute** (stocké en base, compatible Vercel) : 5 échecs pour un même compte depuis une même adresse, 20 pour un même compte toutes adresses confondues, 30 par adresse IP, en 15 min → blocage temporaire (HTTP 429). Un inconnu qui se trompe exprès sur le compte d'un directeur ne bloque que lui-même. Inscriptions d'écoles limitées par IP.
* **Isolation fermée par défaut** : une requête ne voit aucune école tant qu'elle n'est pas authentifiée ; seules la connexion, les notifications de paiement, les tâches planifiées et la santé travaillent explicitement sur toutes les écoles (`get_platform_db`).
* **Aucun service tiers dans le navigateur** : polices, icônes et Chart.js sont servis par EducSN (`frontend/vendor`), la CSP n'autorise que le site lui-même ; l'adresse IP des visiteurs n'est transmise ni à Google ni à un CDN.
* **Paiements** : la ligne de paiement est verrouillée pendant sa confirmation (notification et retour du parent simultanés : un seul reçu, un seul message) ; les messages d'erreur de l'opérateur restent dans les journaux, le parent voit un message clair.
* **Journal d'audit** des actions sensibles (paiements, comptes, notes, justificatifs, abonnements, imports) : `GET /api/audit` (directeur : son école ; super-admin : tout).
* **En-têtes de sécurité** sur l'API et le site (CSP, X-Frame-Options, nosniff, HSTS en production), **SRI** sur les fichiers chargés depuis les CDN. La documentation `/docs` est désactivée en production.

---

## ✅ Tests automatisés & CI

À chaque envoi sur `main` (et sur chaque PR), **GitHub Actions** (`.github/workflows/ci.yml`) vérifie : lint Python (`ruff`), migrations appliquées et conformes aux modèles (`alembic check`), tests sur SQLite **et** PostgreSQL 16, lint JavaScript (`ESLint`). Résultats dans l’onglet *Actions* du dépôt.

Lint en local : `cd backend && ruff check .` · `npm ci && npm run lint`

Les tests de sécurité (authentification, isolation entre écoles, paiements, règles métier) utilisent une base SQLite temporaire :
```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

---

## 🗄️ Base de données & migrations (Alembic)

Le schéma est versionné avec **Alembic** (`backend/migrations/`). Au démarrage, l'API applique automatiquement les migrations en attente (sans jamais supprimer de données) ; une base créée avant Alembic est reconnue et alignée.

Après une modification de `backend/models_educsn.py` :
```bash
cd backend
alembic revision --autogenerate -m "description du changement"
# relire le fichier généré dans migrations/versions/, puis :
alembic upgrade head
```

Les tests tournent sur SQLite par défaut ; pour les lancer sur PostgreSQL (base **jetable**, vidée au lancement) :
```bash
TEST_DATABASE_URL=postgresql://user:motdepasse@localhost:5432/educsn_test python -m pytest
```

---

## 🎭 Tests de parcours (Playwright)

Un vrai navigateur rejoue la vie d'une école : inscription, import, appel (y compris réouverture sans réseau), notes, bulletin, paiement, reçu, export, suppression. L'API et le site démarrent seuls, sur une base jetable.
```bash
pip install -r backend/requirements.txt
npm ci
npx playwright install chromium
npm run test:e2e
```
Pour mesurer les écrans sur une école de taille réelle (base jetable uniquement) : `cd backend && DATABASE_URL=... python ../tools/perf_school.py 1000`. Le nombre de requêtes SQL d'un écran ne doit pas dépendre du nombre d'élèves : `tests/test_performance.py` y veille.

La couverture du backend se mesure avec `cd backend && python -m pytest --cov`.

---

## ☁️ Déploiement Vercel + Supabase

1. **Supabase** : créez un projet, puis copiez la chaîne de connexion *Transaction pooler* (port 6543) dans *Project Settings → Database*.
2. **Vercel** : importez le dépôt, puis définissez les variables d'environnement du projet :
   * `DATABASE_URL` : la chaîne Supabase (ajoutez `?sslmode=require`)
   * `EDUCSN_ENV=production`, `EDUCSN_SECRET_KEY` (longue chaîne aléatoire, différente du développement)
   * `ALLOWED_ORIGINS` : l'URL publique (ex. `https://educsn.vercel.app`)
   * `SUPERADMIN_EMAIL`, `SUPERADMIN_PASSWORD`, `SUPERADMIN_TOTP_SECRET` (double authentification, voir Sécurité), `SAAS_ADMIN_PHONE`
   * `SAAS_WAVE_PHONE`, `SAAS_OM_PHONE` : vos numéros Wave et Orange Money sur lesquels les écoles paient leur abonnement (par défaut `SAAS_ADMIN_PHONE`)
3. **Déployez.** Au premier démarrage, l'API crée les tables via les migrations et le compte super-admin. Les démarrages simultanés sont sérialisés (verrou PostgreSQL).

Sans `DATABASE_URL` PostgreSQL, l'API refuse de démarrer sur Vercel : aucune donnée n'est jamais stockée sur le disque éphémère de la fonction.

---

## 🛟 Sauvegardes et suivi

### Sauvegardes

Chaque nuit, GitHub Actions (`.github/workflows/backup.yml`) sauvegarde la base de production, **chiffre** le fichier, le restaure dans une base jetable pour vérifier qu'il est utilisable, puis le garde 30 jours. Le fichier contient des données de mineurs : il est chiffré, les journaux n'affichent aucune donnée ni aucun chiffre, et **le dépôt doit rester privé** (la sauvegarde refuse de tourner sinon). Toute personne ayant accès au dépôt peut télécharger ces fichiers chiffrés : limitez les accès.

**À configurer une fois** dans *Settings → Secrets and variables → Actions* du dépôt. Tant que ce n'est pas fait, l'exécution échoue volontairement, pour que l'absence de sauvegarde ne passe pas inaperçue :
* `BACKUP_DATABASE_URL` : la chaîne Supabase *Session pooler* (port 5432). Pas le *Transaction pooler* (6543), que `pg_dump` ne supporte pas, ni la connexion directe, en IPv6 seulement.
* `BACKUP_PASSPHRASE` : une longue phrase aléatoire, par exemple `openssl rand -base64 48`. **Gardez-en une copie hors de GitHub (gestionnaire de mots de passe) : sans elle, aucune sauvegarde n'est récupérable**, et GitHub ne permet pas de relire un secret.

Lancez ensuite *Actions → Sauvegarde → Run workflow* et vérifiez que l'exécution réussit.

### Restaurer la production

À faire au calme, et de préférence à deux. **Commencez toujours par une base neuve, jamais par-dessus la base en service.**
1. Téléchargez le dernier artefact de *Actions → Sauvegarde* et décompressez-le.
2. Créez un nouveau projet Supabase et copiez sa chaîne *Session pooler*.
3. Restaurez avec un client PostgreSQL de version égale ou supérieure à celle de la sauvegarde :
```bash
gpg --decrypt educsn_AAAAMMJJ_HHMM.dump.gpg | pg_restore --dbname="<chaîne de la nouvelle base>" --schema=public --no-owner --no-privileges --exit-on-error
```
4. Vérifiez les données, puis pointez `DATABASE_URL` (Vercel) vers la nouvelle base et redéployez.

### Suivi

* **Journaux** : en production, une ligne JSON par requête (route, statut, durée, identifiant renvoyé dans l'en-tête `X-Request-ID`), visible dans les logs Vercel. Jamais l'URL réelle ni le contenu de la requête.
* **Erreurs** : renseignez `SENTRY_DSN` dans Vercel pour activer Sentry (choisissez la région UE à la création du compte). Seuls le type de l'erreur et sa position dans le code partent, jamais son message ni les données. Sans cette variable, rien n'est envoyé.
* **Disponibilité** : `GET /api/health` répond 200 si l'API joint la base, 503 sinon. À brancher sur un service de surveillance externe.

---

## 🧱 Isolation entre écoles

Deux protections indépendantes empêchent une école d'accéder aux données d'une autre :

1. **Dans le code** : chaque route vérifie que l'objet demandé appartient à l'école de l'utilisateur (`backend/deps.py`). `tests/test_tenant_isolation.py` attaque chaque route avec les comptes d'une autre école ; une nouvelle route avec un identifiant fait échouer ce test tant qu'elle n'y est pas ajoutée.
2. **Dans la base PostgreSQL** (migration `0012`, row-level security) : l'application travaille sous le rôle `educsn_app`, qui ne peut pas contourner les règles, et chaque transaction ne voit que les lignes de l'école de l'utilisateur connecté. Une requête qui oublierait de filtrer par école ne renverrait donc rien d'une autre école. Seuls la connexion, les tâches planifiées et la console EducSN travaillent sur toutes les écoles (`platform_scope`). `tests/test_row_level_security.py` le vérifie sur PostgreSQL.

**Après chaque déploiement**, `GET /api/health` doit répondre `"isolation": "active"`. `"inactive"` signifie que l'utilisateur de la base n'a pas pu créer le rôle `educsn_app` : le site fonctionne avec la seule protection du code, et il faut corriger les droits sans attendre. Toute nouvelle table qui porte un `school_id` doit recevoir sa règle dans une migration (le test échoue sinon).

---

## 🔏 Données personnelles

* **Politique de confidentialité** : page publique `#/confidentialite` (`frontend/components/privacy_portal.js`). **C'est un projet** : avant la première école réelle, faites-la relire par un juriste, complétez les mentions [À COMPLÉTER], puis passez `IS_DRAFT` à `false` et changez `PRIVACY_VERSION`. La version acceptée à l'inscription d'une école est gardée dans le journal d'audit.
* **Export** : le directeur exporte un élève ou tout l'établissement, un parent les données de son enfant (fichier JSON).
* **Suppression** : depuis la fiche de l'élève, le directeur saisit le matricule pour confirmer. Le dossier, les notes, les absences, les bulletins et les messages sont effacés, ainsi que le compte du parent s'il n'a plus d'enfant dans l'école. Les montants encaissés et leurs reçus restent en comptabilité, sans nom. Les sauvegardes conservent ces données jusqu'à 30 jours.
* **Conservation** : chaque jour, `/api/cron/retention` efface les messages de plus d'un an et le journal d'audit de plus de 3 ans (`NOTIFICATION_RETENTION_DAYS`, `AUDIT_RETENTION_DAYS`), sauf les traces de suppression et d'inscription. Les dossiers d'élèves ne sont pas purgés automatiquement : l'application n'enregistre pas encore la date de départ d'un élève.

---

## 🧹 Réinitialisation de la Base de Données

Le démarrage ne supprime jamais de données (il applique seulement les migrations en attente).
Pour effacer volontairement **toutes** les données en développement (refusé si `EDUCSN_ENV=production`) :
```bash
cd backend
python3 seed_educsn.py --reset
```

---

## 📂 Structure du Projet

```text
EducSN/
├── api/index.py                 # Point d'entrée Vercel (serverless)
├── backend/
│   ├── main.py                  # Assemblage de l'application (middleware, routeurs, démarrage)
│   ├── config.py                # Toute la configuration (variables d'environnement / .env)
│   ├── database.py              # Connexion SQLAlchemy (SQLite en dev, PostgreSQL/Supabase en prod)
│   ├── models_educsn.py         # Modèles de données (multi-établissements)
│   ├── security.py              # Hachage des mots de passe (bcrypt) & jetons JWT
│   ├── deps.py                  # Authentification, rôles, isolation par école
│   ├── seed_educsn.py           # Application des migrations (--reset en dev uniquement)
│   ├── routers/                 # Routes HTTP par domaine
│   │   ├── auth.py              #   inscription, connexion, activation, mot de passe
│   │   ├── team.py              #   équipe & comptes (directeur)
│   │   ├── dashboard.py         #   statistiques, classes, risque de décrochage, alertes
│   │   ├── students.py          #   élèves, fiche élève, import
│   │   ├── pedagogy.py          #   notes, présences, justificatifs, emploi du temps
│   │   ├── payments.py          #   scolarité (demandes, tranches, espèces)
│   │   ├── mobile_money.py      #   Wave / Orange Money (demandes, confirmation)
│   │   ├── notifications.py     #   messages aux parents
│   │   ├── saas.py              #   console super-admin
│   │   └── whatsapp.py          #   liens WhatsApp
│   ├── schemas/                 # Formats des requêtes / réponses (Pydantic)
│   ├── services/                # Logique métier (comptes, paiements, risque, notifications)
│   ├── migrations/              # Migrations Alembic
│   └── tests/                   # Tests pytest (SQLite ou PostgreSQL)
├── frontend/
│   ├── index.html, style.css    # Page principale et styles (dont impression A4)
│   ├── app.js                   # Navigation, rôles, session
│   ├── api.js                   # Appels à l'API (jeton, échappement HTML)
│   └── components/              # Écrans par rôle
└── vercel.json                  # Configuration Vercel
```

---

## 📜 Licence & Crédits

Développé par l'équipe **EDUCSN** — Plateforme de gestion scolaire locale & connectée au Sénégal.
