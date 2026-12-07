/* FAQ locale : procédures stables, sans requête IA ni accès aux données métier. */
const FRAMAT_FAQ = Object.freeze([
 {id:'create',category:'Commandes',question:'Comment créer un Dossier Jaune ?',answer:'Ouvrez Commandes, puis utilisez le bouton de création si votre rôle le permet. Renseignez les informations du lancement et validez. Un numéro ORLI peut être ajouté lorsqu’il est disponible.',view:'launches',keywords:'nouveau lancement créer dossier ORLI',permission:'launch.create'},
 {id:'find-order',category:'Commandes',question:'Comment retrouver une commande ?',answer:'Ouvrez Commandes et recherchez sa référence, son nom ou son client. Seules les commandes auxquelles vous avez accès sont affichées.',view:'launches',keywords:'recherche référence lancement client'},
 {id:'folders',category:'Documents',question:'À quoi servent les sous-dossiers de couleur ?',answer:'Chaque Dossier Jaune est organisé en sous-dossiers jaune, rose, bleu et vert. Ouvrez leur checklist pour connaître les pièces attendues et leur état. Vos habilitations déterminent les sous-dossiers accessibles.',view:'launches',keywords:'classement checklist couleurs'},
 {id:'upload',category:'Documents',question:'Comment déposer un document ?',answer:'Ouvrez la commande, choisissez le sous-dossier et la pièce attendue, puis utilisez la commande de dépôt si vous y êtes habilité. Vérifiez la catégorie et les informations proposées avant de confirmer.',view:'launches',keywords:'import fichier ajout pdf OCR'},
 {id:'search',category:'Documents',question:'Comment retrouver ou consulter une pièce ?',answer:'Utilisez la recherche documentaire ou ouvrez directement la commande et son sous-dossier. Les résultats respectent vos droits. Sélectionnez une pièce pour consulter son aperçu lorsque son format le permet.',view:'search',keywords:'recherche pdf aperçu sans télécharger OCR'},
 {id:'versions',category:'Documents',question:'Comment consulter les anciennes versions d’un document ?',answer:'Ouvrez la pièce dans le dossier de la commande et consultez les versions et l’historique disponibles. Vérifiez la version active avant de vous en servir. Les opérations de modification et de suppression dépendent de vos droits.',view:'launches',keywords:'historique modification version suppression audit'},
 {id:'validation',category:'Travail quotidien',question:'Comment connaître les actions à traiter ?',answer:'Consultez Mes actions ou le tableau de bord. Les alertes, échéances et contrôles vous orientent vers les dossiers concernés. Une priorité proposée ne remplace pas une décision humaine.',view:'home',keywords:'urgence priorité retard validation échéance'},
 {id:'notifications',category:'Travail quotidien',question:'Où consulter mes notifications ?',answer:'Ouvrez Notifications pour retrouver les événements qui vous concernent. Utilisez le lien vers le dossier ou l’action associée lorsque celui-ci est disponible.',view:'notifications',keywords:'alerte message rappel'},
 {id:'password',category:'Comptes et accès',question:'Comment modifier mon mot de passe ?',answer:'Ouvrez Mon compte et utilisez le formulaire de changement de mot de passe avec votre mot de passe actuel. En cas d’oubli, contactez un administrateur ou le responsable informatique. La récupération autonome n’est pas encore disponible.',view:'account',keywords:'connexion oublié identifiant sécurité MFA'},
 {id:'rights',category:'Comptes et accès',question:'Pourquoi ne vois-je pas une commande ou une pièce ?',answer:'Les droits sont attribués par rôle et, selon votre profil, par commande et sous-dossier. Demandez au responsable habilité de vérifier votre affectation. Une URL directe ne contourne pas ces contrôles.',view:null,keywords:'permission accès interdit habilitation'},
 {id:'client',category:'Clients et partages',question:'Comment activer ou suspendre un compte Client ?',answer:'Ouvrez la gestion des clients. Examinez les demandes d’inscription et activez uniquement les comptes autorisés. Vous pouvez suspendre un compte si nécessaire.',view:'clients',keywords:'inscription portail accès client',admin:true},
 {id:'sharing',category:'Clients et partages',question:'Comment transmettre une pièce à un client ?',answer:'Dans la commande concernée, utilisez la fonction de publication client si elle est disponible et autorisée. Contrôlez le destinataire et la version choisie. Le retrait bloque les nouveaux accès à la publication, mais ne peut pas reprendre une copie déjà téléchargée.',view:'launches',keywords:'partage publication retirer téléchargement'},
 {id:'mail',category:'Administration',question:'Pourquoi un email automatique ne part-il pas ?',answer:'Dans Messagerie, vérifiez le mode d’envoi, l’état du worker, les règles actives et les erreurs du fournisseur. Le mode simulation ne transmet aucun email. Ne renvoyez pas un message dont la livraison est incertaine sans vérification.',view:'messaging',keywords:'smtp gmail oauth file envoi erreur simulation',admin:true},
 {id:'admin',category:'Administration',question:'Comment gérer les comptes et habilitations internes ?',answer:'Ouvrez Collaborateurs et habilitations pour gérer les comptes et leurs affectations. Limitez les droits aux besoins de chaque personne et vérifiez les accès après modification.',view:'access',keywords:'rôle utilisateur permission administrateur',admin:true},
 {id:'chatbot',category:'Intelligence artificielle',question:'Quelle est la différence entre la FAQ et le chatbot métier ?',answer:'La FAQ présente des procédures écrites et ne lance aucun modèle d’IA. Le chatbot métier recherche des informations sur vos commandes, documents et notes accessibles. Vérifiez ses sources et signalez toute réponse incorrecte.',view:'chatbot',keywords:'assistant navigation ollama IA intelligence'},
 {id:'report',category:'Travail quotidien',question:'Comment signaler une difficulté ou une anomalie ?',answer:'Ouvrez Recette pilote, puis Signaler un problème. Indiquez la fonctionnalité concernée, les étapes de reproduction, le résultat attendu et le résultat observé. N’incluez pas de secrets ni de données confidentielles.',view:'pilot',keywords:'bug erreur assistance support retour recette'}
]);
function faqNormalize(value){
 return String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
}
function faqVisible(entry, user, hasPermission){
 return (!entry.admin||Boolean(user?.admin))&&(!entry.permission||hasPermission(entry.permission));
}
function faqMatches(entry, query){
 const words=faqNormalize(query).split(' ').filter(Boolean);
 const haystack=faqNormalize([entry.category,entry.question,entry.answer,entry.keywords].join(' '));
 return words.every(word=>haystack.includes(word));
}
function faqPage(){
 state.view='assistant'; // Preserve internal route and existing links.
 const entries=FRAMAT_FAQ.filter(entry=>faqVisible(entry,state.me,can));
 const categories=[...new Set(entries.map(entry=>entry.category))];
 let category='', query='';
 mount(`<section class="fr-faq" aria-labelledby="faq-title">
 <header class="fr-faq-header"><div><p class="fr-faq-kicker">RESSOURCES / AIDE</p><h1 id="faq-title">FAQ</h1><p>Les réponses aux questions fréquentes sur l’utilisation de Framatex.</p></div><span class="fr-faq-local">${icon('info')} Aide locale</span></header>
 <div class="fr-faq-search"><label for="faq-search">Que souhaitez-vous savoir ?</label><div class="fr-faq-input">${icon('search')}<input id="faq-search" type="search" placeholder="Rechercher une question, une procédure…" autocomplete="off"><button type="button" id="faq-clear" class="secondary" hidden>Effacer</button></div></div>
 <div class="fr-faq-layout"><nav class="fr-faq-categories" aria-label="Catégories FAQ"><h2>Catégories</h2>${['',...categories].map(c=>`<button type="button" data-faq-category="${e(c)}" aria-pressed="${!c}">${e(c||'Toutes les questions')}<span>${c?entries.filter(entry=>entry.category===c).length:entries.length}</span></button>`).join('')}</nav>
 <section class="fr-faq-results" aria-label="Questions et réponses"><p id="faq-count" role="status" aria-live="polite"></p><div id="faq-results"></div></section></div>
 <footer class="fr-faq-footer"><div><strong>Vous ne trouvez pas votre réponse ?</strong><p>Pour une question sur vos données métier, ouvrez le chatbot. Pour une difficulté, signalez un problème.</p></div><div><button type="button" class="secondary" data-view="chatbot">Chatbot métier ${icon('arrow')}</button><button type="button" class="secondary" data-view="pilot">Signaler un problème ${icon('arrow')}</button></div></footer></section>`,'FAQ');
 const search=app.querySelector('#faq-search'), clear=app.querySelector('#faq-clear'), results=app.querySelector('#faq-results');
 function render(){
  const filtered=entries.filter(entry=>(!category||entry.category===category)&&faqMatches(entry,query));
  app.querySelector('#faq-count').textContent=filtered.length+' question'+(filtered.length===1?'':'s');
  clear.hidden=!query;
  app.querySelectorAll('[data-faq-category]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.faqCategory===category)));
  results.innerHTML=filtered.length?filtered.map(entry=>{
   const available=entry.view&&Boolean(app.querySelector('.sidebar [data-view="'+entry.view+'"], .sidebar [data-ops-view="'+entry.view+'"], .sidebar [data-acc-view="'+entry.view+'"]'));
   return `<details class="fr-faq-item"><summary><span><small>${e(entry.category)}</small><strong>${e(entry.question)}</strong></span><span class="fr-faq-toggle" aria-hidden="true"></span></summary><div class="fr-faq-answer"><p>${e(entry.answer)}</p>${available?`<button type="button" class="secondary" data-faq-view="${e(entry.view)}">Ouvrir la rubrique ${icon('arrow')}</button>`:''}</div></details>`;
  }).join(''):'<div class="fr-faq-empty"><strong>Aucune question trouvée.</strong><p>Essayez un autre mot ou une autre catégorie.</p></div>';
  results.querySelectorAll('[data-faq-view]').forEach(button=>button.addEventListener('click',()=>navigate(button.dataset.faqView)));
 }
 search.addEventListener('input',()=>{query=search.value;render()});
 clear.addEventListener('click',()=>{search.value='';query='';render();search.focus()});
 app.querySelectorAll('[data-faq-category]').forEach(button=>button.addEventListener('click',()=>{category=button.dataset.faqCategory;render()}));
 render();
}
