// Public privacy policy. DRAFT until reviewed by a lawyer: the banner and every [À COMPLÉTER]
// must be gone before the first real school. Change PRIVACY_VERSION when the text changes: the
// version accepted by each school at registration is recorded.

export const PRIVACY_VERSION = 'projet-2026-11';
const IS_DRAFT = true;

const section = (title, body) => `<section class="privacy-section"><h2>${title}</h2>${body}</section>`;
const list = (items) => `<ul>${items.map(i => `<li>${i}</li>`).join('')}</ul>`;

export function renderPrivacyPortal(container) {
    container.innerHTML = `
        <article class="privacy-page">
            <button type="button" id="privacy-back" class="table-action-btn u-mb-16">← Retour</button>
            <h1 class="view-title">Politique de confidentialité</h1>
            ${IS_DRAFT ? `<div class="subscription-banner warning u-mb-16" role="note">
                <strong>Projet en cours de validation juridique.</strong> Ce texte n'a pas encore été relu par un juriste, et les mentions [À COMPLÉTER] restent à renseigner.
            </div>` : ''}
            <p>EducSN aide les établissements scolaires du Sénégal à gérer leurs élèves, leurs notes, leurs présences et leurs paiements. Beaucoup de ces données concernent des enfants : cette page explique lesquelles sont utilisées, pourquoi, et quels sont vos droits, dans le cadre de la loi sénégalaise n° 2008-12 sur la protection des données à caractère personnel.</p>

            ${section('Qui est responsable de vos données', `
                <p><strong>Votre établissement</strong> décide des données enregistrées et de leur usage : il est le responsable du traitement. <strong>EducSN</strong> fournit l'outil et traite les données pour le compte de l'établissement.</p>
                <p>Éditeur d'EducSN : [À COMPLÉTER : nom de la structure, adresse]. Contact pour les données personnelles : [À COMPLÉTER : adresse e-mail]. Déclaration auprès de la Commission de protection des données personnelles (CDP) : [À COMPLÉTER : numéro de récépissé].</p>
            `)}

            ${section('Les données utilisées', list([
                '<strong>Élèves :</strong> nom, prénom, matricule, date de naissance, classe.',
                '<strong>Scolarité :</strong> notes, appréciations, bulletins, présences, absences et leurs motifs, indicateur de risque de décrochage.',
                '<strong>Parents :</strong> nom, numéro de téléphone, e-mail éventuel, messages reçus, choix concernant les SMS.',
                "<strong>Paiements :</strong> montants, dates, moyen de paiement, références et reçus. EducSN n'enregistre pas de code secret Mobile Money ni de numéro de carte.",
                "<strong>Personnel de l'établissement :</strong> nom, rôle, e-mail, téléphone.",
                '<strong>Sécurité :</strong> journal des actions sensibles (qui a fait quoi, quand), tentatives de connexion.',
            ]))}

            ${section('Pourquoi ces données sont utilisées', list([
                "Assurer le suivi scolaire : appel, notes, bulletins, emploi du temps et devoirs.",
                'Gérer la scolarité : frais, paiements et reçus.',
                'Informer les familles : absences, paiements, bulletins et alertes.',
                "Signaler aux directeurs les élèves à suivre. Cet indicateur est un score calculé à partir des absences, des résultats, des frais échus et de la discipline. C'est une aide à la décision : il ne décide rien automatiquement.",
                "Protéger le service : sécurité des comptes, sauvegardes et correction des erreurs.",
            ]))}
            <p>Ces données ne sont ni vendues, ni utilisées pour de la publicité.</p>

            ${section('Enfants', `<p>Les données d'un enfant sont enregistrées par son établissement. Ses parents ou tuteurs y accèdent depuis leur espace et exercent ses droits en son nom. Les messages sont adressés aux parents.</p>`)}

            ${section('Qui voit ces données', `
                ${list([
                    "<strong>L'établissement :</strong> la direction et la comptabilité ; chaque enseignant ne voit que ses classes et ses matières.",
                    "<strong>Les parents :</strong> uniquement leurs propres enfants.",
                    "<strong>Les prestataires techniques d'EducSN :</strong> Vercel (hébergement de l'application), Supabase (base de données), GitHub (code et sauvegardes chiffrées), PayDunya (paiement en ligne, si activé), Orange (envoi des SMS, si activé), Sentry (suivi des erreurs techniques, si activé, sans données personnelles).",
                ])}
                <p>Certains de ces prestataires peuvent héberger les données hors du Sénégal : [À COMPLÉTER : pays concernés et garanties, après validation juridique].</p>
            `)}

            ${section('Combien de temps elles sont conservées', `
                <p>Durées proposées, à valider :</p>
                ${list([
                    "<strong>Messages aux parents :</strong> 1 an, puis effacement automatique.",
                    "<strong>Journal des actions sensibles :</strong> 3 ans, puis effacement automatique. La trace des suppressions et de l'acceptation de cette politique est conservée.",
                    "<strong>Dossier de l'élève :</strong> tant que l'établissement l'utilise, jusqu'à sa suppression par la direction. [À COMPLÉTER : durée après le départ de l'élève.]",
                    "<strong>Paiements et reçus :</strong> conservés pour la comptabilité de l'établissement, sans le nom de l'élève une fois son dossier supprimé. [À COMPLÉTER : durée légale.]",
                    "<strong>Sauvegardes chiffrées :</strong> 30 jours. Une donnée supprimée peut donc y subsister jusqu'à 30 jours.",
                ])}
            `)}

            ${section('Vos droits', `
                <p>Vous pouvez demander l'accès à vos données ou à celles de votre enfant, leur correction ou leur suppression, et vous opposer à certains usages. En pratique :</p>
                ${list([
                    "<strong>Consulter et télécharger :</strong> depuis votre espace parent (« Télécharger ses données »).",
                    "<strong>Corriger ou supprimer :</strong> adressez-vous à la direction de l'établissement, qui peut le faire directement. La suppression efface le dossier de l'élève ; seuls les montants déjà encaissés restent dans la comptabilité, sans nom.",
                    "<strong>Refuser les SMS :</strong> depuis la page « Messages » de votre espace.",
                ])}
                <p>En cas de difficulté, vous pouvez saisir la Commission de protection des données personnelles (CDP) du Sénégal.</p>
            `)}

            ${section('Sécurité', `<p>Connexions chiffrées, mots de passe jamais stockés en clair, accès limités selon le rôle, journal des actions sensibles et sauvegardes chiffrées testées chaque nuit. Pour faire l'appel sans réseau, la liste des classes reste sur le téléphone de l'enseignant (noms et matricules), ainsi que les motifs d'absence jusqu'à l'envoi de l'appel ; une déconnexion volontaire les efface.</p>`)}

            <p class="u-fs-sm u-muted">Version : ${PRIVACY_VERSION}</p>
        </article>
    `;

    container.querySelector('#privacy-back').addEventListener('click', () => {
        // Opened in a new tab from the registration form: no page to go back to
        if (window.history.length > 1) window.history.back();
        else window.location.hash = '#/';
    });
}
