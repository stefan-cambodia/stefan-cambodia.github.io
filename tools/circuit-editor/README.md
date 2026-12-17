# Éditeur de circuits

Un outil pour dessiner un circuit sur les routes d'OpenStreetMap et l'envoyer à
**3D Buggy / Dustline Rally** et à **Cambodia Rally**. On clique des points de passage,
le tracé suit les routes entre eux, et l'éditeur écrit un fichier `.cambotrack.json`
que les deux jeux savent lire (format : [`FORMAT.md`](FORMAT.md), schéma :
[`cambotrack.schema.json`](cambotrack.schema.json)).

> **Où en sont les jeux (27 novembre 2026).** Seul 3D Buggy lit les circuits : l'écran
> « Circuits perso » est dans sa branche `main`. Cambodia Rally garde le sien sur une
> branche non fusionnée, par décision de Stefan (pas maintenant, peut-être jamais). Le
> format reste commun aux deux jeux, et la case « Cambodia Rally » des réglages n'écrit
> que le champ `games` du fichier.

L'outil tient dans **un seul fichier**, [`index.html`](index.html), plus la bibliothèque
des objets du jeu qu'il charge à côté de lui ([`objects-library.js`](objects-library.js),
voir [Les objets posés](#les-objets-posés)) : pas de framework, pas d'étape de compilation. Il est prévu pour un **navigateur d'ordinateur** (souris,
clavier, grand écran).

- En ligne, une fois publié : `https://stefan-cambodia.github.io/tools/circuit-editor/`
- Comme un programme de l'ordinateur : `tools/circuit-editor/editeur-circuits.sh --install`
  l'installe pour l'utilisateur. Il copie la page dans `~/.local/share/editeur-circuits/`,
  crée la commande `editeur-circuits` (`~/.local/bin/editeur-circuits`) et l'entrée
  « Éditeur de circuits » du menu des applications. La commande ouvre l'éditeur dans une
  fenêtre à lui (le mode application de Chrome ou de Chromium, sinon un onglet du navigateur
  par défaut). La copie installée ne dépend plus du dépôt : relancer `--install` depuis un
  dossier plus récent la met à jour, `--where` dit d'où elle vient, `--uninstall` retire
  tout. Sans installation, `editeur-circuits.sh` ouvre la page du dossier où il se trouve.
- À la main : ouvrir `index.html` dans un navigateur (`file://`), ou `python3 -m http.server`
  à la racine du dépôt puis `http://localhost:8000/tools/circuit-editor/`.

## Les langues

L'éditeur parle **français, anglais et khmer** : le choix est dans la barre du haut (le
globe), gardé dans le navigateur ; sans choix, la langue du navigateur décide (français,
khmer, sinon anglais). Changer de langue recharge la page et reprend le tracé en cours sans
rien demander. `?lang=en` (ou `fr`, `km`) dans l'adresse force une langue. Les nombres et
les dates suivent la langue ; en khmer, la police Noto Sans Khmer est prise sur Google
Fonts si l'ordinateur n'en a pas. Les noms des 454 objets de la bibliothèque et de leurs
familles sont traduits aussi ; la recherche d'objets et de commandes trouve les mots de la
langue choisie. Le fichier exporté, lui, ne change pas avec la langue.

Pour qui traduit : le français est la source, écrit dans `index.html` ; chaque texte affiché
passe par `tr()`, qui le cherche dans `i18n.js` (à côté de la page, copié par l'installeur) :
un texte tel quel, ou un modèle où `{1}`, `{2}`… tiennent ce qui varie (nombres, noms), eux-mêmes
traduits quand ils le peuvent. Un texte absent reste en français. Pour la liste de tout ce
que la page affiche : `CIRCUIT_I18N_COLLECT=textes.json python3 test/e2e_playwright.py`
(le parcours des tests en français, chaque texte relevé) ; le test du navigateur compte les
textes restés en français en anglais et en khmer (aucun aujourd'hui).

## L'écran

- **La barre du haut** : les menus **Fichier** (nouveau, ouvrir, Mes circuits, garder,
  télécharger, copier, envoyer, ouvrir un tracé GPS, ajouter des photos, ouvrir la boîte
  de dépôt de la Factory), **Édition** (annuler, rétablir, les outils, boucle ou spéciale, inverser le
  sens, tout effacer), **Affichage** (voir tout le
  circuit, charger les routes, le fond plan, satellite ou relief, masquer le panneau, aller
  à une étape) et **Aide** (pour commencer, raccourcis, mode d'emploi, format). À côté : le
  **nom du circuit** (le même que dans Réglages), **Garder** et **Télécharger**.
- **Commandes** (<kbd>Ctrl</kbd>+<kbd>K</kbd>) : taper ce qu'on veut faire (« satellite »,
  « photos », « télécharger »…), Entrée. Toutes les commandes des menus y sont.
- **Les étapes** du panneau sont numérotées, de 1 Tracé à 6 Envoi ; une étape faite est
  cochée (le tracé roule, le circuit a un nom, le relief est chargé, des photos ou des
  objets sont là). Les explications longues sont repliées sous « En savoir plus ».
- **Pour commencer** : sur une carte vide, une carte d'accueil donne les trois gestes
  (aller au lieu, charger les routes, cliquer sur les routes) et les autres départs (des
  photos, un fichier, Mes circuits). Elle part dès que les routes sont là ; le menu Aide la
  rappelle.
- **Clic droit sur la carte** : ce qu'on peut faire à cet endroit (poser l'objet choisi, un
  point de passage, l'insérer dans le tracé, centrer, charger les routes autour, copier les
  coordonnées). Sur un point ou un objet, le clic droit le supprime, comme avant.
- **Sur la carte** : une fois les routes chargées, une ligne dit où cliquer (le départ, puis
  plus loin) et une légende donne le sens des couleurs (grande route, petite route, piste,
  le tracé). Dans « Mes circuits », chaque circuit gardé a le dessin de son tracé.
- **Points de passage** (étape Tracé) : la liste des points, chacun à sa distance du départ
  en mètres de jeu ; « Voir » y amène la carte, « Retirer » l'enlève (Ctrl+Z le remet).
- **D'une étape à l'autre** : au pied de chaque étape, « Suivant » et le retour à la
  précédente. L'étape Envoi dit d'abord si le circuit est prêt (son nom, sa longueur, ses
  objets et photos) ou ce qui manque, avec le bouton pour y aller.
- **Annuler sans chercher** : un message qui dit ce qu'« Annuler » reprendrait (tracé effacé,
  objets posés ou retirés) porte le bouton lui-même. La barre dit quand le brouillon a été
  gardé dans le navigateur.
- **Réglages** : le nom, les tours, l'échelle, les jeux, le décor et l'auteur sont en vue ;
  l'identifiant, les largeurs, l'espacement, les checkpoints, le lissage et les options sont
  sous « Réglages avancés » (ouverts d'eux-mêmes si l'identifiant est faux).
- **Objets** : les derniers choisis sont en tête (« Utilisés récemment », gardés dans le
  navigateur) ; l'écart ne se demande que pour une ligne.
- **Raccourcis** (<kbd>?</kbd> les montre tous) : <kbd>Ctrl</kbd>+<kbd>S</kbd> garder,
  <kbd>Ctrl</kbd>+<kbd>Maj</kbd>+<kbd>S</kbd> télécharger, <kbd>Ctrl</kbd>+<kbd>O</kbd>
  ouvrir, <kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Y</kbd> annuler, rétablir ;
  <kbd>A</kbd> ajouter, <kbd>M</kbd> modifier, <kbd>F</kbd> voir tout le circuit,
  <kbd>L</kbd> charger les routes, <kbd>P</kbd> masquer le panneau, <kbd>1</kbd> à
  <kbd>6</kbd> les étapes ; pour les objets <kbd>R</kbd>, <kbd>Suppr</kbd>, <kbd>Échap</kbd>.

## En trois étapes

### 1. Tracer

1. Cadrer la carte sur la zone voulue : la recherche (taper un lieu, puis **Entrée**),
   le bouton « Lieux » (Angkor, Siem Reap, Kampot, Bokor, Kep, Phnom Penh) ou la souris.
2. « **Charger les routes de la zone** » : les routes de la vue apparaissent en surimpression.
   Chaque chargement s'ajoute aux précédents ; un cadre en pointillé montre ce qui est déjà
   chargé. Au-delà d'environ 1 500 km², l'éditeur demande de zoomer. Une zone déjà chargée
   lors d'une visite précédente revient aussitôt, sans attendre le serveur
   ([Les routes gardées](#les-routes-gardées)).
3. Outil « **Ajouter** » : un clic sur une route pose un point de passage, recalé sur la
   route la plus proche (à moins de 20 pixels). Entre deux points, le tracé prend le plus
   court chemin par les routes. Pour l'obliger à passer ailleurs, ajouter un point.
4. Corriger :
   - **déplacer** un point en le faisant glisser (il se recale) ;
   - **insérer** un point : outil « Modifier », puis un clic sur le tracé ;
   - **supprimer** un point : clic droit dessus (ou un clic, puis « Supprimer ce point ») ;
   - **annuler / rétablir** : Ctrl+Z / Ctrl+Y, ou les flèches sous la carte ;
   - **inverser** le sens, **tout effacer** : les deux derniers boutons.

   Le tracé en cours est gardé à chaque changement (dans le navigateur, sur cet
   ordinateur). On peut fermer l'éditeur : à l'ouverture suivante il propose de le
   **reprendre**, avec ses réglages et son relief ([Le tracé en cours](#le-tracé-en-cours)).
5. Onglet « Tracé » : **Boucle** ou **Spéciale** (d'un point A à un point B), et
   « Autoriser les pistes ».

   **Spéciale entre deux lieux** (dans le même onglet, ou Édition → « Spéciale entre deux
   lieux… ») : un départ et une arrivée par leur nom (« Otres Beach, Sihanoukville »,
   « Victory Hill, Sihanoukville ») ou leurs coordonnées (« 10.57, 103.55 »), puis
   « Tracer la spéciale » (ou Entrée). L'éditeur cherche les deux lieux (Nominatim, une
   demande par seconde), charge les routes dans un couloir de cadres le long de la ligne
   droite qui les relie (les routes gardées sur l'ordinateur d'abord, une zone refusée
   par les serveurs en quarts), pose chaque point sur la route la plus proche (jusqu'à
   1,5 km) et trace la spéciale. Si la route sort du couloir (une colline, une baie),
   il en charge un plus large, une fois. Le nom du circuit, s'il est vide, devient
   « Départ → Arrivée ». Jusqu'à 60 km à vol d'oiseau ; un seul « Annuler » revient au
   tracé d'avant. Essayé le 29 novembre 2026 : Otres Beach → Victory Hill, 10,11 km de
   route trouvés en 76 s depuis rien, avec les vrais serveurs.

   **Tracé GPS** (dans le même onglet, Fichier → « Ouvrir un tracé GPS… », Ctrl+K, ou un
   fichier `.gpx` ou `.geojson` déposé sur la carte) : un trajet enregistré par un
   téléphone ou un GPS devient un circuit sur les routes. L'éditeur lit le GPX (les
   `trkpt`, sinon les `rtept`) ou le GeoJSON (chaque `LineString` et `MultiLineString`,
   l'une après l'autre ; les points, comme les photos d'une trace de la Factory, sont
   laissés), charge les routes autour (500 m de marge, gardées sur l'ordinateur d'abord) et
   y cale le trajet :
   - le trajet est simplifié (à 10 m près : le bruit du GPS s'en va, les virages restent)
     et coupé en tronçons de 250 m au plus ; un point de passage est posé au milieu de
     chacun, jamais dans un virage, sur la route à moins de 40 m qui va dans le même sens
     (une rue en travers compte 30 m de plus) ;
   - un tronçon dont la route n'a pas la longueur du trajet (à 25 % et 30 m près) est
     recoupé en son milieu, jusqu'à sept fois ;
   - les points que le circuit passe de toute façon (à 20 m près, sans l'allonger, en
     restant partout à moins de 40 m du trajet) sont retirés, comme un point posé dans une
     rue de côté ou sur l'autre chaussée d'une route à deux chaussées ;
   - **les allers-retours sur place sont laissés de côté** : là où le trajet repart sur ses
     pas (150° de virage ou plus sur 20 m) et revient à moins de 15 m de son aller sur 30 m
     au moins (une impasse, un tour à pied autour d'un marché, le début de
     l'enregistrement), le circuit ne le suit pas, la voiture ne pouvant pas y faire
     demi-tour ; un vrai lacet, dont les deux voies s'écartent, est gardé. Un point de
     passage où le circuit ferait demi-tour (posé après un coin, sur la rue qui continue)
     est retiré de même ;
   - **boucle ou spéciale** : une boucle quand les deux bouts du trajet sont à moins de
     5 % de sa longueur (60 m au moins, 300 m au plus), sinon une spéciale ; le bouton de
     l'onglet change l'un en l'autre.

   L'encadré dit la longueur du circuit, le nombre de points, l'écart entre les deux bouts,
   les allers-retours laissés de côté (en orange sur la carte) et le trajet loin des routes
   (plus de 35 m sur 60 m au moins, en rouge : le circuit y passe par la route la plus
   proche). Le trajet reste sur la carte en pointillé bleu (« Masquer la trace »). Le nom du
   circuit, s'il est vide, prend celui du trajet (ou du fichier). Ensuite tout se corrige
   comme un tracé posé à la main, et un seul « Annuler » revient au tracé d'avant.
   Essayé le 16 décembre 2026 sur la boucle du marché aux crabes de Kep (trace de la
   Factory, 629 positions, 4,5 km enregistrés) : une boucle de 3,3 km par trois points de
   passage, à 30 m au plus du trajet, après environ 1 km d'allers-retours à pied autour du
   marché laissés de côté ; le fichier exporté n'a que l'avertissement « court ».

   On y lit la longueur réelle, la longueur de jeu, le temps
   estimé (17,75 m de jeu par seconde, la vitesse de référence des jeux), le nombre de
   checkpoints et de portes bonus, et les avertissements :
   - la même route empruntée deux fois ;
   - le tracé qui se croise ;
   - une épingle de moins de 8 m de rayon (en mètres de jeu, après lissage) ;
   - un demi-tour sur place : le tracé qui revient sur ses pas, au bout d'une impasse
     ou à un point posé dans une rue de côté (150° de virage ou plus sur 16 m de jeu).
     La voiture doit s'y arrêter et manœuvrer, le pilote automatique s'y bloque ; la
     carte de l'onglet Envoi le dit aussi (« ⚠ Prêt, mais un demi-tour sur place ») ;
   - moins de 1,5 km ou plus de 40 km de jeu.

   Un tronçon sans chemin est dessiné en **pointillé rouge**, avec la raison : routes non
   chargées entre les deux points, ou classe de route non autorisée.

   **Portes et tremplins** (encadré de l'onglet, ou menu Édition) : les portes bonus sur
   les lignes droites (environ une par kilomètre), posées à la main, ou aucune ; les
   tremplins placés par le jeu (comme avant), posés à la main, ou aucun. À la main :
   « Poser des portes » ou « Poser des tremplins », puis un clic sur le tracé (ou tout
   près) en pose un au point le plus proche ; un clic sur sa marque le retire, Ctrl+Z le
   remet, Échap arrête. La liste dit où chacun est, en mètres de jeu depuis le départ.
   Chaque marque reste à sa place sur la Terre quand le tracé change ailleurs. Un tremplin
   dans un virage est signalé (la voiture sauterait hors de la route) ; un tremplin à
   moins de 60 m de jeu du départ ou de l'arrivée, à moins de 40 m du précédent, ou une
   marque à plus de 60 m du tracé ne va pas dans le fichier, et la page le dit. Les
   tremplins posés à la main vont dans le champ `jumps`, qui entre dans le hash ; sans ce
   choix, le fichier est celui qu'il était (voir `FORMAT.md`).
   Un rond-point d'OpenStreetMap que le tracé emprunte devient un anneau complet autour
   de son île (case « Ronds-points en anneau », cochée) : le parcours en fait le tour dans
   le sens de la circulation, et dans le jeu on peut passer de l'autre côté du monument ;
   un monument posé sur le rond-point va au centre de l'île. Le champ `roundabouts` entre
   dans le hash ; un tracé sans rond-point reste le fichier qu'il était.
   Boîte « Tronçons » : le genre de lieu que traverse chaque tronçon (front de mer,
   marché, boulevard, colline boisée, bungalows, plage). On choisit un genre puis on
   clique sur le tracé là où il commence ; les tronçons sont colorés sur la carte, et un
   clic sur l'un d'eux montre la photo prise le plus près et change son genre d'un clic.
   Le champ `stretches` est hors du hash (voir `FORMAT.md`, Tronçons).
6. Onglet « Réglages » : nom, identifiant (le nom du fichier publié), auteur, jeux visés,
   tours, échelle (2,5 par défaut), largeur, espacement des points, checkpoints, rayon de
   lissage.
7. Onglet « Relief » : relief réel ou circuit plat, échelle verticale, lissage du relief,
   profil d'altitude et dénivelé positif ([Le lissage du relief](#le-lissage-du-relief)).
   Le profil montre la carte : l'endroit survolé y apparaît en orange, avec sa distance et
   son altitude, et un clic y amène la carte.

8. Onglet « Photos » : des photos prises le long du parcours ([Les photos](#les-photos)).

### 2. Envoyer

Onglet « Envoi » :

- « **Envoyer au jeu** » écrit `tracks/<identifiant>.cambotrack.json` sur la branche `main`
  du site, puis met à jour le catalogue `tracks/index.json`. Il faut un jeton GitHub
  ([voir plus bas](#jeton-github)). L'éditeur affiche ensuite les adresses du circuit et du
  catalogue.
- « **Télécharger** » enregistre le fichier, « **Copier** » le met dans le presse-papiers.
- « **Mes circuits** » : la liste des circuits gardés sur cet ordinateur. « Garder ce
  circuit » y range le tracé en cours, et tout circuit téléchargé, copié ou envoyé y entre
  de lui-même ; un clic le rouvre, « Nouveau circuit » repart d'un tracé et d'un nom vides
  ([Mes circuits](#mes-circuits)).
- « **Ouvrir…** » recharge un fichier `.cambotrack.json` pour le modifier : son tracé est
  redessiné à partir de ses points, les routes de sa zone sont chargées, et le parcours est
  recalculé depuis ses points de passage. Si la carte n'a pas changé entre-temps, le circuit
  ressort identique, hash compris.

Renvoyer un circuit avec le même identifiant **remplace** le précédent.

« **Circuits publiés** » (même onglet, avec le jeton) : la liste que le catalogue du site
propose aux jeux, lue sur GitHub même (pas dans un cache). « Retirer », puis « Oui,
retirer », enlève d'abord la ligne du circuit du catalogue (les jeux cessent de le proposer
au téléchargement, après au plus 5 minutes de cache), puis son fichier du site. Un joueur
qui l'a déjà téléchargé le garde, avec ses meilleurs temps. Deux commits sur `main` :
`Custom tracks: catalogue without <id>`, `Custom tracks: remove <id>`.

**Mettre à jour les circuits publiés** : quand une recette de l'ordinateur est plus récente
que celle qu'un circuit publié porte (un paquet de la Factory pris de nouveau, un objet
retouché dans l'atelier), l'éditeur le dit et renvoie ces circuits en un clic. À
l'affichage des « Circuits publiés », il relit chaque circuit du catalogue sur GitHub ;
ceux qui ont une version plus ancienne d'une recette sont marqués (« Recette plus récente
sur cet ordinateur : … ») et un encadré propose « Mettre à jour « <circuit> » » ou « Mettre
à jour les N circuits ». Le même encadré paraît sous « Arrivés de la Factory » juste après
« Prendre » (pour la recette de ce paquet seulement ; le bouton « Mettre à jour les circuits
publiés… » d'un paquet déjà pris le refait). Une recette du fichier n'est remplacée que par
une datée plus tard (`updated`), jamais par une plus ancienne ; rien d'autre du fichier ne
bouge : les recettes sont hors du hash, la route et son hash restent, les records des
joueurs aussi. Chaque fichier est relu juste avant d'être écrit, puis le catalogue une
fois : ces circuits y prennent une nouvelle date, et le jeu les propose en mise à jour
(« Circuits perso → Actualiser »). Commits : `Custom tracks: update <id> (newer recipe:
<sorte>)`, puis `Custom tracks: catalogue entry for <id>, …`. Sans jeton, l'encadré dit où
le coller.

### 3. Jouer

Dans le jeu : « **Circuits perso → Actualiser** ». Le nouveau circuit peut mettre quelques
minutes à apparaître ([Publication](#publication)).

## Jeton GitHub

« Envoyer au jeu » écrit dans le dépôt du site au nom de la personne qui tient le jeton. Il
faut un jeton à **accès fin**, limité à ce seul dépôt :

1. Sur GitHub : *Settings → Developer settings → Personal access tokens → Fine-grained
   tokens → Generate new token*.
2. *Resource owner* : `stefan-cambodia`. Donner un nom et une date d'expiration.
3. *Repository access* : « Only select repositories », et seulement
   `stefan-cambodia/stefan-cambodia.github.io`.
4. *Permissions → Repository permissions → Contents* : « **Read and write** ». Rien d'autre
   (GitHub ajoute de lui-même « Metadata : Read-only »).
5. *Generate token*, copier le jeton (il commence par `github_pat_`) et le coller dans
   l'onglet « Envoi » de l'éditeur.

Ce que l'éditeur fait du jeton :

- il ne part que vers `api.github.com`, dans l'en-tête `Authorization` ;
- il n'est **jamais** écrit dans un circuit, dans le catalogue ni dans un fichier ;
- il n'est gardé d'une visite à l'autre que si la case « Mémoriser le jeton sur cet
  appareil » est cochée (dans le `localStorage` du navigateur) ; la décocher l'efface
  aussitôt.

Un jeton perdu ou montré par erreur se révoque sur la même page de GitHub. Le dépôt et la
branche visés sont des constantes en tête du script d'interface de `index.html`
(`GITHUB_OWNER`, `GITHUB_REPO`, `GITHUB_BRANCH`, `TRACKS_DIR`).

## Ce que contient le fichier

Le format et toutes ses règles sont dans [`FORMAT.md`](FORMAT.md). Voici les choix de
l'éditeur là où le format laisse la main.

| Sujet | Choix |
|---|---|
| Routes chargées | `way[highway]`, sans `footway`, `steps`, `pedestrian`, `construction`, `proposed`, `abandoned`, ni les surfaces (`area=yes`). |
| Classes du routage | `trunk`, `primary`, `secondary`, `tertiary`, leurs `_link`, `unclassified`, `residential`, et `track` si « Autoriser les pistes » est coché. La liste est écrite dans `allowed_classes`. |
| Routage | Le plus court chemin (Dijkstra), sans préférence de classe ; les sens uniques sont ignorés. |
| Projection | Plan tangent local centré sur le départ, calculé par les coordonnées ECEF de WGS84 (et son inverse pour « Ouvrir »). |
| Lissage | Moyenne glissante sur le tracé rééchantillonné tous les mètres réels ; le rayon est en mètres de jeu (15 par défaut : un angle droit donne un virage d'environ 10 m de rayon). Extrémités fixes pour une spéciale, fenêtre circulaire pour une boucle. |
| Points | Un point tous les `spacing` mètres de jeu le long de la courbe ; la boucle est divisée en pas égaux, fermeture comprise. Au-delà de 20 000 points, l'espacement est relevé et l'éditeur le dit. |
| Largeur | Largeur de base (11 m) ; 8 m sur les pistes si l'option est cochée ; sur un pont dont la carte donne la largeur, `clamp(1,4 × largeur, 6, largeur de base)`. La largeur varie d'au plus 25 cm par mètre de jeu. |
| Surface | `surface=` d'OSM ramené à la table `asphalt, concrete, paved, gravel, dirt, sand, unknown`. Sans indication : `asphalt` de `trunk` à `tertiary`, `dirt` pour une piste, `unknown` ailleurs. |
| Ouvrages | `bridge=*` donne le drapeau 1, `tunnel=*` le drapeau 2 (sauf valeur `no`). |
| Checkpoints | À intervalles égaux : un tous les 1 000 m de jeu jusqu'à 12 km, un tous les 2 000 m au-delà (ou la valeur saisie) ; jamais à moins de 150 m du départ ou de l'arrivée ; 200 au plus. |
| Portes bonus | Environ une par kilomètre, seulement là où la courbure reste sous 1/300 m⁻¹ sur 60 m de part et d'autre, à 600 m au moins de la précédente et à 150 m au moins d'un checkpoint, du départ et de l'arrivée. Case décochée : `"gates": []`. |
| Relief | Une altitude tous les 30 m réels environ, lissée sur 90 m (ou sur 300 ou 600 m après retrait des bosses et des creux plus étroits, selon « Lissage du relief »), puis pentes limitées à 30 % (le format en tolère 60). `elevation: null` et tous les `y` à zéro si le relief est décoché. |
| Nombres du hash | `scale` et `vertical_scale` sont écrits arrondis au millième, `road_width` et `spacing` au centième, comme les points le sont au centimètre : aucune valeur du fichier n'est à cheval sur un arrondi du hash. |
| Demi-tours | Un aller-retour de moins de 30 m à un point de passage (point posé juste à côté d'un carrefour) est retiré de l'export, et signalé. |
| Champ `editor` | Les réglages propres à l'éditeur (lissage, options de largeur, checkpoints, portes, et `relief_smooth_m` quand le lissage du relief n'est pas « Normal ») sont rangés dans un champ `editor`, pour « Ouvrir ». Les jeux l'ignorent, comme tout champ inconnu. |

Pour vérifier un fichier à la main :

```sh
node tools/circuit-editor/test/validate.mjs tracks/mon-circuit.cambotrack.json
```

## Le tracé en cours

À chaque changement, l'éditeur range le dessin dans le `localStorage` du navigateur, sous
la clé `circuit-editor.draft` : les points de passage, les champs du formulaire, le cadre
du parcours et les altitudes déjà reçues pour lui. Jamais le jeton GitHub.

- À l'ouverture, s'il trouve un dessin, il affiche « Un tracé en cours a été retrouvé »
  avec son nom, son nombre de points et sa date. « **Reprendre** » remet le formulaire et
  les points, reprend les routes sur lesquelles il a été dessiné
  ([Les routes gardées](#les-routes-gardées) ; à défaut une demande à Overpass pour le cadre
  du parcours, comme « Ouvrir… ») et recalcule le tracé ; les altitudes gardées ne sont pas
  redemandées à Open-Meteo. Si la carte n'a pas changé, le circuit repris a le même hash
  qu'avant.
- « **Ignorer** » referme la proposition. Le dessin reste gardé jusqu'à ce qu'un nouveau
  tracé prenne sa place, c'est-à-dire dès le premier point posé.
- « Tout effacer » l'oublie (« Annuler » le fait revenir, et il est gardé de nouveau).
- Le navigateur ne demande plus confirmation à la fermeture, sauf s'il n'a pas pu garder le
  dessin (navigation privée).

Le dessin gardé appartient au navigateur et à l'adresse de la page : la copie installée
et la page ouverte depuis un dossier (`file://`) partagent le même, la page publiée sur le
site a le sien. Pour passer un circuit d'un ordinateur à un autre, « Télécharger » puis
« Ouvrir… ».

## Les photos

Les photos **ne sont pas affichées dans le jeu**. Elles décrivent les lieux du parcours à
qui habillera le circuit : ce qu'on voit devant, à gauche, à droite. Elles sont donc
gardées petites (320 pixels au plus grand côté, 10 à 20 ko pour une photo de téléphone),
assez pour décrire un endroit et vite lues.

L'onglet « Photos » importe des photos qui portent leur position GPS dans leurs
métadonnées (Exif), comme celles d'un téléphone dont la localisation de l'appareil photo
est activée. « Ajouter des photos… » ou un dépôt de fichiers sur la carte ; plusieurs à la
fois, ou une archive `.zip`.

Deux formats sont lus : le **JPEG** et le **HEIC** (les photos « haute efficacité » des
Samsung et des iPhone). Le navigateur d'un ordinateur n'affiche pas le HEIC : l'éditeur lit
lui-même sa position, puis charge un décodeur (libheif, 2 Mo, la première fois qu'il en
faut un) pour en tirer l'image réduite. Compter environ une seconde et demie par photo de
12 mégapixels, et une connexion pour ce premier chargement.

**On peut commencer par les photos.** Sans tracé, l'éditeur prend toutes celles qui ont une
position, centre la carte sur elles, charge les routes autour (500 m de marge : celles déjà
chargées ou gardées sur l'ordinateur, sinon une requête Overpass) et propose un tracé qui
passe par chaque lieu, dans l'ordre de prise de vue : un point de passage sur la route la
plus proche de chaque lieu (à moins de l'écart admis). Il reste à l'adapter : type de
circuit (boucle ou spéciale), points à déplacer ou à ajouter, échelle. Un seul « Annuler »
retire les photos et le tracé proposé.

Essayé le 27 novembre 2026 avec un album Google Photos de 23 photos HEIC prises autour d'un
étang de Kampot : 43 s en tout (lecture, décodage, routes), 7 lieux, une boucle de 679 m
réels autour de l'étang, refermée par la rue voisine (voir « Pas de demi-tour » plus bas).
Seule retouche : l'échelle, car un tour de 679 m réels fait moins des 400 m de jeu demandés
à l'échelle 2,5 ; à 1,25, 525 m de jeu. 3D Buggy construit ce fichier en 0,14 s et son pilote
automatique en boucle les trois tours en 90 s.

**Depuis un album Google Photos** : sur photos.google.com, ouvrir l'album, menu ⋮ puis
« Tout télécharger » ; Google donne un `.zip` des photos d'origine, à donner tel quel à
l'éditeur. Vérifié le 27 novembre 2026 sur un album de 23 photos HEIC d'un Samsung : les
positions GPS et les dates y sont (le bloc de métadonnées est placé après l'image, l'éditeur
le trouve où qu'il soit). Les dossiers de l'archive sont parcourus, ce qui n'est pas un JPEG est refusé
avec sa raison. (L'accès direct par l'API de Google n'est pas possible pour cet usage :
Google retire la position des photos qu'il donne aux applications, « all the Exif metadata
except the location metadata », et ne laisse plus lire les albums existants depuis le
31 mars 2025.)

### Lieux et rôles

Les photos prises au même endroit (à moins de 30 m de la première) forment un **lieu**,
numéroté le long du parcours. À chaque lieu, dans l'ordre de prise de vue (date de
l'Exif, puis nom du fichier) :

1. **devant** : la route qui vient, dans le sens du circuit ;
2. **à gauche** ;
3. **à droite** ;
4. les suivantes sont **en plus**, pour mieux décrire l'endroit.

La liste de l'onglet suit les lieux ; chaque photo a un menu pour changer son rôle (les
autres photos du lieu prennent alors les rôles restants, dans l'ordre). Si l'appareil a
noté sa direction (boussole), l'éditeur la compare à la route et prévient quand elle
contredit le rôle : « D'après la boussole de l'appareil, elle regarde à gauche (−57° par
rapport à la route) ». « Annuler » défait un changement de rôle.

### Le tri

Chaque photo est comparée au **tracé du circuit** :

| Cas | Ce qui se passe |
|---|---|
| Prise à moins de l'**écart admis** du parcours (100 m réels par défaut, réglable de 5 à 2 000 m) | **Acceptée.** Elle est écrite dans le fichier, à sa place au bord de la route (point le plus proche, côté gauche ou droit, distance). La première photo d'un **nouveau lieu** fait de la route la plus proche un **point de passage**, inséré dans le tronçon le plus proche ; si un point de passage est déjà à moins de 10 m, rien n'est ajouté. |
| Prise plus loin | **Gardée**, en rouge sur la carte et dans la liste (« à 1 175 m du parcours : elle ne sera pas dans le fichier »), sans point de passage : au tracé d'aller la chercher, ou à la corbeille de la retirer. |
| Sans position, ou position nulle (l'appareil n'avait pas capté les satellites) | Refusée, avec la raison. |
| Pas un JPEG, image illisible, déjà importée, plus de 24 photos | Refusée, avec la raison. |

Il faut donc tracer le circuit avant d'importer les photos. Un import se défait d'un
« Annuler » (photos et points de passage ensemble). Une photo acceptée reste dans la
liste ; si le tracé change ensuite et s'en éloigne au-delà de l'écart admis, elle est
signalée en rouge et laissée hors du fichier. La corbeille retire une photo ; son point de
passage reste.

Dans le fichier (champ `photos`, [`FORMAT.md`](FORMAT.md)), chaque photo garde son lieu
et son rôle, sa position, son altitude, sa date et sa direction de prise de vue, sa place
dans le repère du circuit, et l'image réduite, réencodée en JPEG : **aucune autre
métadonnée** de la photo d'origine n'y passe. Les photos n'entrent pas dans le hash : la
route reste la même. **Un circuit envoyé au jeu est public, ses photos aussi.** Les jeux
ignorent ce champ (le circuit se joue comme avant, vérifié avec 3D Buggy le 27 novembre 2026).

Les images sont gardées sur l'ordinateur (IndexedDB, table `photos`, les 200 plus
récentes) pour que le tracé en cours et « Mes circuits » retrouvent leurs photos ; « Ouvrir… »
les relit dans le fichier.

### Lire les photos d'un circuit

```sh
node tools/circuit-editor/photos-brief.mjs mon-circuit.cambotrack.json [dossier]
```

écrit une image par photo (`lieu-01-devant.jpg`, `lieu-01-gauche.jpg`…) et une fiche
`brief.md` : pour chaque lieu, sa distance depuis le départ, sa position, et pour chaque
photo son rôle, le côté de la route, ce que dit la boussole. Le dossier par défaut est
`mon-circuit.photos/` à côté du fichier.

## Le décor du lieu réel

À l'export (« Télécharger », « Copier », « Envoyer au jeu »), l'éditeur lit autour du
parcours le décor du lieu réel et l'écrit dans le fichier (champ `scenery`,
[`FORMAT.md`](FORMAT.md), « Décor »), sans aucune autre aide :

- les **bâtiments** à moins de 150 m réels du parcours et pas sur la route, chacun en un
  rectangle (centre, longueur, largeur, orientation), avec sa hauteur et sa sorte quand
  elles sont connues (habitation, commerce, culte, école, hôtel…) ;
- l'**eau** : étangs, lacs, rivières larges, avec leur contour ;
- la **couverture du sol** sur une grille, 400 m réels autour du parcours : bâti,
  cultures, forêt, herbe, broussaille, sol nu, zone humide, mangrove, eau.
- les **rues** d'OpenStreetMap à moins de 150 m réels du parcours, sauf celles qu'il
  emprunte : leur tracé, leur classe (grande route, rue, desserte, piste) et leur
  revêtement. Aucune n'est retirée, comme dans la réalité ; le jeu les pose au sol et
  ferme chacune par une rangée de barrières là où elle rejoint le circuit, qui reste le
  seul chemin.

Les données viennent d'**Overture Maps** (version 2026-11-18.0) : les bâtiments
d'OpenStreetMap et de Microsoft (beaucoup plus complets qu'OpenStreetMap seul au
Cambodge : 237 bâtiments autour de l'étang de Kampot, contre 28 dans OpenStreetMap),
l'eau et l'usage du sol d'OpenStreetMap, la couverture du sol d'ESA WorldCover. Overture
les publie en deux archives (`buildings.pmtiles`, 181 Go, et `base.pmtiles`) que
l'éditeur lit par petits morceaux (requêtes HTTP « Range ») : pour un circuit de ville,
deux tuiles et un demi-mégaoctet, en deux secondes. Les tuiles lues restent en mémoire
tant que la page est ouverte. Les rues viennent des routes OpenStreetMap chargées sur
la carte quand elles couvrent les 150 m autour du parcours ; sinon de celles gardées sur
cet ordinateur ou d'une demande à Overpass, dans un graphe à part : le tracé à l'écran
ne bouge pas.

Le décor apparaît sur la carte (bâtiments en brun, eau en bleu, rues en gris) et la ligne
d'export le résume : « Décor : 237 bâtiments, 5 plans d'eau, sol : bâti 66 %, eau 26 %…
88 rues gardées, fermées par des barrières au bord du circuit. ». La case
« Décor du lieu réel » (onglet Réglages) le retire du fichier. Si Overture ne répond pas,
le fichier part sans décor et la ligne d'export le dit. Au-delà de 160 tuiles (un très
long circuit), le décor est laissé de côté.

Le décor n'entre pas dans le hash. Un jeu qui ne le connaît pas construit son décor
habituel. 3D Buggy le construit (bâtiments, eau, sol, rues et leurs barrières) : voir
`docs/CUSTOM_TRACKS.md` du jeu.

## Les objets posés

L'onglet **Objets** tient la **bibliothèque de tous les objets de décor de 3D Buggy** :
454 objets, avec une vignette, un nom en français et leur taille dans le jeu (arbres,
herbes et rochers, maisons khmères et compartiments de Kampot, étals, gens, motos et
tuk-tuks, animaux, panneaux, rizières, bateaux, obstacles, services publics (commissariat, école, centre de santé, poste), commerces (station-service, banque, supérette, pharmacie, café, maison d'hôtes, réparateur de motos), route et réseaux (poteaux électriques, antenne relais, feux, panneaux stop et de limitation), lieux de culte (vihear, grand portail et kot d'une pagode, sala, stoupas familiaux, Bouddha et autel de Neak Ta de bord de route, temple chinois, mosquée cham, banian sacré), fêtes et vie de la rue (tente de mariage, tour de sono, marché de nuit, chariots de jus de canne et de grillades, bar karaoké, terrain de volley, montagne de sable du Nouvel An), village, rivière et côte (four à briques, rizerie, carrelet, maison flottante, marché aux crabes, paillotes à hamacs de Kep, cuisine de sucre de palme), la rue et ses véhicules (portique « Bienvenue », monument de rond-point, villa et maisons de borey, bijouterie-changeur, coin des motodops, cyclo, pick-up surchargé, camion-benne de latérite), grands bâtiments de ville (hôtel, immeubles de chambres, compartiment moderne haut, marché couvert, bâtiment administratif), scènes de la vie (famille à moto, quête des moines, écoliers à vélo, joueurs d'ouk, tisserande de krama, danse apsara, contrôle de police, maçons, sieste en tuk-tuk, garçon sur buffle…), marchés et cuisine de rue (kuy teav, num banh chok, insectes frits, fruits, café glacé, brochettes, num pang…), fermes et campagne (poivre de Kampot, durians, manguiers, lotus, bambous, kapokiers, termitières, zébus, battage du riz…), artisans (potière de Kampong Chhnang, tailleur de pierre, forge, vannière, nattes, sculpteur sur bois, four à charbon, num banh chok, tisserande de soie), cérémonies et jeux (pirogue de course, funérailles, bénédiction de maison, ring de Kun Khmer, combat de coqs, jeux du Nouvel An, Pchum Ben, cortège de mariage, Kathin), chargements et transports (train de bambou, bac sur le Mékong, camion d'ouvrières, motos aux cochons, aux volailles et aux tuyaux, camion en panne, chantier de route, livreur de glace), au bord de l'eau (paillotes de pique-nique, transats de Kep, kayaks, pêcheurs à la ligne, baignade au ponton, aérobic du soir, bateau du coucher de soleil, amoureux au banc, barque à crevettes grillées), monuments d'Angkor, de
Kampot et de Bokor, monuments des paysages…). Le champ « Chercher » trouve un objet par son
nom (en français et dans la langue de la page), son identifiant (des mots anglais :
`boat`, `stupa`) ou sa famille, sans tenir compte des accents ni des majuscules. Chaque mot
tapé doit se retrouver (« maison pilotis ») au début d'un mot ; quelques mots de tous les
jours valent aussi leurs équivalents, en français, en anglais et en khmer : « temple »
trouve les pagodes, les vihears et les stoupas, « voiture » les berlines, les tuk-tuks et
les cyclos, « arbre », « bateau », « animal », « marché », « moine », « fête »,
« artisan »… (`LIB_WORDS`, entiers seulement : « wat » ne trouve pas « water »). « Famille »
ne montre qu'un groupe ; la liste complète, elle, a un intertitre par famille avec son
nombre d'objets. Elle commence par le Cambodge (maisons khmères, la rue, les commerces, les
services, les lieux de culte, les fêtes, la vie du village, puis la campagne, Angkor et
Kampot) ; les objets des autres paysages du jeu (pins, cactus…) viennent après.

Une **étoile** au coin d'une vignette met l'objet dans les **Favoris**, au-dessus de la
liste, gardés sur cet ordinateur (clé `circuit-editor.favorite-objects`) ; l'étoile
encore l'en retire.

**D'après photo** (dans « Famille », au-dessus des familles) : les objets modélisés d'après
une photo de l'auteur, en plus de leur famille (la statue équestre de Kampot est aussi dans
« Monuments et statues »). Leur vignette porte la marque « photo », et son info-bulle le dit.
Dans le jeu, c'est `FROM_PHOTO` de `tools/object_library.gd` : la photo, son jour et sa
fiche dans la médiathèque (champ `ph` d'une ligne de la bibliothèque).

- **Poser** : un clic sur un objet de la bibliothèque, puis un clic sur la carte, autant de
  fois qu'il faut ; <kbd>Échap</kbd> arrête. Tant qu'un objet est choisi, son emprise suit
  le pointeur en pointillé orange. Un objet posé à moins de 300 m réels du parcours regarde
  la route ; plus loin, il prend l'orientation du dernier objet ; <kbd>R</kbd> pendant la
  pose le tourne à la main (et la route ne décide plus, jusqu'à ce qu'on arrête la pose).
- **Poser en ligne** : « En ligne » pose une rangée droite entre deux clics ; « Le long du
  tracé » pose une rangée qui suit le parcours entre deux clics, à la distance et du côté du
  premier clic, chaque objet face à la route (sur la route même : dans le sens de la
  course), et passe le départ d'une boucle sans revenir en arrière. « Écart » : les mètres
  réels entre deux objets (vide : selon la taille de l'objet). Les objets à venir
  s'affichent en pointillé avant le second clic ; une rangée s'annule d'un seul Ctrl+Z
  (400 objets au plus par rangée). Pour des palmiers le long d'une avenue, des lampadaires,
  une clôture, des poteaux électriques.
- **Sur la carte**, chaque objet a sa vignette dans un rond, son emprise au sol à sa
  vraie taille (un mètre de jeu vaut l'échelle du circuit en mètres réels : une pagode de
  22 m fait 54 m sur la carte à l'échelle 2,5), et une flèche vers sa face avant. Vert :
  un petit objet ; violet : une construction ; orange : l'objet choisi.
- **Modifier** : glisser une vignette déplace l'objet ; un clic le choisit ; l'onglet
  donne alors son orientation (curseur, « Tourner de 90° », « Face à la route »), sa taille
  (de × 0,5 à × 2), « Dupliquer » (une copie juste à côté) et « Supprimer ». <kbd>R</kbd>
  tourne de 15° (<kbd>Maj</kbd>+<kbd>R</kbd> dans l'autre sens), <kbd>Suppr</kbd> ou un clic
  droit supprime. Ctrl+Z et Ctrl+Y annulent et rétablissent, comme pour le tracé.
- **Retoucher** (sous la taille d'un objet choisi) : pour cet objet seulement, ses
  **couleurs principales** (les deux ou trois qui couvrent le plus de sa surface, données
  par la bibliothèque : une case de couleur pour chacune) et ses **proportions**
  (largeur, hauteur, profondeur, de × 0,5 à × 2 chacune, en plus de la taille). Un aperçu
  montre la vignette recolorée et étirée (à peu près : le jeu, lui, recolore le modèle
  même). Sur la carte, un objet retouché a sa vignette cerclée de bleu et son emprise
  étirée. « Comme dans le jeu » retire la retouche. Chaque changement s'annule d'un
  Ctrl+Z. Le jeu construit l'objet ainsi, ses collisions et son emprise étirées avec lui
  ([`FORMAT.md`](FORMAT.md), « Objets posés », la retouche).
- La liste « Objets posés » les compte par sorte ; un clic montre le suivant sur la carte.

Les objets sont gardés avec le tracé en cours et dans « Mes circuits », et écrits dans le
fichier (champ `objects`, [`FORMAT.md`](FORMAT.md), « Objets posés ») dans le repère des
points : l'éditeur, lui, les garde sur la Terre, si bien qu'ils restent en place quand le
départ du circuit change. « Ouvrir… » les remet où ils étaient. Ils n'entrent pas dans le
hash. 3D Buggy les construit exactement là, au sol, avec leurs collisions, et sa végétation
et son décor leur laissent la place (voir `docs/CUSTOM_TRACKS.md` du jeu).

La bibliothèque vient du jeu lui-même : dans le dépôt de 3D Buggy,
`godot --path . -s tools/object_library.gd -- <ce dossier>/objects-library.js` (avec un
écran : les vignettes sont rendues par le moteur) la réécrit en une quarantaine de
secondes. La liste des objets possibles est `custom_tracks/custom_objects.gd` : tout le
décor du jeu, sauf le mobilier de course (arches, portes, tremplins, chevrons, panneaux de
pub du moteur) et les pièces qui n'ont de sens que posées en ligne par les règles d'une
étape (murs d'enceinte, ponts, digue). À relancer quand un objet est ajouté au jeu. Sans ce
fichier, l'onglet le dit et les objets déjà posés restent dans le fichier.

### Améliorer un objet

**Tout objet de la bibliothèque** peut être demandé meilleur : le crayon au coin de sa
vignette, ou **Améliorer…** sous un objet posé. On dit ce qui ne va pas (« le toit est bleu,
pas rouge ; deux étages ») et on joint jusqu'à six photos : celles du circuit, la plus proche
de l'objet posé d'abord (cochée d'office à moins de 30 m), puis celles de la médiathèque à
moins de 80 m. La demande est rangée dans la médiathèque quand elle est ouverte
(`geomedia/requests/<id>.json` : une photo de la médiathèque y est nommée par sa fiche, une
photo du circuit y est jointe réduite), sinon sur cet ordinateur (clé
`circuit-editor.requests`), et passe dans la médiathèque dès qu'elle s'ouvre. La liste
« Demandes d'amélioration » de l'onglet les montre, en attente ou faites ; une demande en
attente peut être retirée.

Qui modélise (aujourd'hui Claude dans le dépôt de 3D Buggy ; voir la feuille de route pour
la suite) lit les demandes en attente, change l'objet dans le jeu, refait la bibliothèque,
et écrit dans la demande `"status": "done"` et `"done": {"date", "note"}` (ce qui a changé,
le commit) : l'éditeur la montre alors « faite ». Une demande :

```json
{"v": 1, "id": "r20261201081500-ab12", "kind": "improve", "object": "kampot_equestrian_statue",
 "object_name": "Statue équestre de Kampot", "text": "Le cheval est trop court.",
 "photos": [{"name": "20261201_093838.heic", "media": "0b97821e42cc5ac4", "lat": 10.599, "lon": 104.184}],
 "at": {"lat": 10.599, "lon": 104.184}, "circuit": {"id": "testcircuit2", "name": "Test circuit 2"},
 "status": "open", "created": "2026-12-01T08:15:00Z", "by": "circuit-editor", "done": null}
```

### Fabriquer un objet (l'atelier)

Un monument qui manque à la bibliothèque se fabrique ici, sans attendre une version du
jeu : **Fabriquer un objet…** (onglet Objets, ou menu Édition) ouvre l'**atelier d'objets**.
Un objet y est une **recette** : une liste de formes simples (boîte, cylindre, cône,
sphère, toit à deux pans), chacune avec sa place, sa taille, sa couleur et sa matière
(mate, peinte, métal, verre, lumineuse). Le jeu construit l'objet de cette liste au
chargement du circuit, comme ses objets écrits en code ; le fichier du circuit porte la
recette (champ `recipes`, [`FORMAT.md`](FORMAT.md), « Objets faits de données »).

- **La vue** montre l'objet en 3D, sur un quadrillage d'un mètre ; la flèche rouge au sol
  est son avant (le côté tourné vers la route quand on le pose). Glisser tourne la vue,
  <kbd>Maj</kbd> + glisser la déplace, la molette approche, « Voir tout » recadre.
- **Les pièces** : « + Boîte », « + Cylindre »… pose une pièce sur la pièce choisie, dans sa
  couleur. Un clic dans la vue ou dans la liste choisit une pièce ; on la règle par ses
  nombres (place, taille, rotations en degrés, couleur, matière ; pour un cylindre, la
  section du haut, de 0 pour un cône à 2 pour un évasement, et le nombre de faces : 4
  donne une section carrée, donc un tronc de pyramide), on la glisse dans la vue (elle
  reste à sa hauteur), ou on la pousse aux flèches du clavier (10 cm, 50 cm avec
  <kbd>Maj</kbd> ; <kbd>Page ↑</kbd> et <kbd>Page ↓</kbd> la montent et la descendent).
  « Dupliquer », « En miroir » (sa jumelle de l'autre côté du milieu), « Supprimer la
  pièce ». Ctrl+Z et Ctrl+Y annulent et rétablissent dans l'atelier seulement.
- **Le coût** : 200 pièces au plus, et un coût de 3 000 (une boîte 12, un toit 8, un
  cylindre 4 par face, une sphère jusqu'à 352) : de quoi faire un monument, pas de quoi
  ralentir le téléphone. La ligne sous le nom donne la taille de l'objet et son coût.
- **Les collisions** : un obstacle (par défaut), un obstacle mou, ou aucune. Le jeu les
  déduit des pièces basses de l'objet (celles qui commencent sous 1,6 m) : sous un
  portique on passe, contre ses poteaux on s'arrête.
- **Enregistrer** range l'objet dans la bibliothèque, famille « Faits de données » (en
  tête de la liste), avec une vignette dessinée sur place. Il se pose, se tourne, se
  duplique et se **retouche** comme les autres ; « Modifier dans l'atelier… » (sous un objet
  posé, ou le crayon de sa vignette) le rouvre. Une recette modifiée change tous les
  objets de cette sorte déjà posés.
- **Partager sur le site** écrit la recette dans la bibliothèque partagée
  (`tracks/objects.json` du site, avec le jeton de l'onglet Envoi) : tout éditeur la
  propose alors, une minute ou deux plus tard. Sans partage, l'objet reste sur cet
  ordinateur (clé `circuit-editor.recipes`). « Retirer du partage » l'enlève du site.
- **La recette en texte (JSON)** : pour la copier, ou en coller une autre et
  l'appliquer.

Un circuit ouvert apporte ses recettes : elles sont gardées sur l'ordinateur quand il
n'en a pas de plus récentes. L'éditeur lit la bibliothèque partagée à l'ouverture et en
garde la dernière lecture (clé `circuit-editor.recipes-shared`) pour les jours sans réseau.
Sans WebGL, la vue manque mais l'objet se règle quand même par ses nombres.

La statue équestre de Kampot, que 3D Buggy modélise en code, est refaite en recette dans
la bibliothèque partagée (« Statue équestre de Kampot (recette) », 156 pièces) :
[`recipes/statue_equestre_kampot.py`](recipes/statue_equestre_kampot.py) l'écrit à partir
des mêmes mesures. Posées côte à côte, les deux se comparent.

La première recette tirée d'un vrai objet est aussi dans la bibliothèque partagée :
« Statue du parc de Kampot (d'après photo) » (`statue_parc_kampot`, 140 pièces), un cavalier
sur un animal, maillé par Chantrea 3D Factory (TripoSR, d'une seule photo de face) puis
réécrit par `from_mesh.py` ; sa hauteur, 7,2 m, est donnée à la main (un modèle génératif
n'a pas d'échelle).

**Une recette tirée d'un modèle 3D** (étape 28) :
[`recipes/from_mesh.py`](recipes/from_mesh.py) réécrit un modèle `.glb`, tel que
[Chantrea 3D Factory](https://github.com/stefan-cambodia/3dfactory) les fait à partir de
photos (photogrammétrie, TripoSR, TRELLIS) ou tel que n'importe quel programme les exporte,
en boîtes colorées et, pour ce qui est rond (une cuve, la cloche d'un stupa, une flèche, un
tronc), en cylindres et cônes. La forme vient du modèle, rien n'est inventé ; la recette
(190 pièces au plus, 8 couleurs au plus) se colle dans l'atelier par « La recette en texte
(JSON) », puis se corrige à la main. Il ne demande que numpy et Pillow, et rend la même
recette pour le même fichier ; il essaie cinq grilles et garde la recette la plus proche du
modèle (environ 20 à 80 s ; `--tries 1` : une seule, quelques secondes).

```
python3 recipes/from_mesh.py modele.glb --height 6.5 --name "Stupa" > recette.json
python3 recipes/from_mesh.py modele.glb --picture cote-a-cote.png --report mesure.json
python3 recipes/from_mesh.py selftest
```

Un modèle génératif n'a pas d'échelle : `--height` lui donne sa hauteur en mètres
(`--scale` sinon, 1 par défaut), `--turn` tourne sa face avant vers `+Z`. Un modèle creux
avec une porte (une niche) est rempli ; l'espace ouvert sous une maison sur pilotis, ou une
charpente ajourée, restent vides. La mesure (`--report`, et l'image `--picture` : le modèle
et la recette de face, de côté et de trois quarts) est le score F de surface, à 1 % et à
3 % de la taille de l'objet : la part de la surface visible de chacun à moins de cette
distance de l'autre. Sur six objets du jeu exportés en GLB (`tools/export_prop_glb.gd` de
3D Buggy), le 4 décembre : à 3 %, 0,97 à 1,0 ; à 1 %, 0,63 (château d'eau, charpente
ajourée) à 0,89 (maison des esprits), 0,76 pour le stupa, 0,75 pour la statue de Kampot
contre 0,94 pour sa recette faite à la main.

### Arrivés de la Factory (la boîte de dépôt)

[Chantrea 3D Factory](https://github.com/stefan-cambodia/3dfactory) modélise de vrais
objets d'après photos et dépose chacun en **paquet** dans une boîte de dépôt : un dossier à
elle sur le disque externe (`editeur-circuits-depot`, aussi gardé dans un dépôt git privé),
à part de la médiathèque. Un paquet, c'est `<sorte>.json` (version 1, type
`chantrea-object` : la recette, le monument et sa place quand il en a une, d'où vient cette
place et sa précision, les mesures du modèle), `<sorte>.png` et `<sorte>-apercu.png`.

Dans l'onglet Objets, l'encadré **« Arrivés de la Factory »** :

- **Ouvrir la boîte de dépôt…** : Chrome demande une fois l'accès au dossier, l'éditeur s'en
  souvient (« Rouvrir la boîte de dépôt » quand Chrome redemande l'autorisation, « Relire »
  après un envoi de la Factory, « Fermer » pour l'oublier). Le disque débranché, l'encadré
  dit que la boîte est absente et le reste de l'éditeur marche comme avant.
- Chaque paquet **nouveau** est listé avec son image (un clic : l'aperçu du modèle complet),
  son nom, sa taille, ses pièces et son coût, son crédit (« Chantrea Systems »), et, pour un
  monument, sa place, d'où elle vient (OpenStreetMap, GPS des photos, à la main) et sa
  précision.
- **Prendre** met la recette dans la bibliothèque de l'ordinateur (famille « Faits de
  données » ; l'éditeur demande avant de remplacer une recette du même nom, ou de prendre le
  nom d'un objet du jeu) et, pour un monument, l'ajoute aux monuments connus de l'éditeur
  (voir « Les monuments ») : il se pose alors tout seul sur un circuit qui passe à moins de
  150 m. Une place venue du GPS est aussitôt recalée sur OpenStreetMap.
- **Refuser…** demande la raison, que la Factory lira.
- Dans les deux cas le paquet est **réécrit dans la boîte** : `"status": "taken"` ou
  `"refused"`, et `"taken": {"date", "note"}`. Seules ces deux entrées changent, le reste du
  texte de la Factory reste au caractère près ; un paquet renvoyé entre-temps n'est pas
  touché. Les paquets déjà pris ou refusés restent listés, repliés (« Poser », « Prendre à
  nouveau », « Mettre à jour les circuits publiés… »).
- Juste après « Prendre », si le jeton GitHub est collé (onglet Envoi), l'éditeur cherche
  les circuits publiés qui portent une version plus ancienne de cette recette et propose de
  les mettre à jour en un clic (voir « Circuits publiés »).
- L'éditeur **ne fait aucun commit git** dans la boîte : sa réponse y est une modification
  du fichier, que la Factory enregistre à part à son envoi suivant (« Réponse de l'éditeur :
  <sorte> (taken|refused) »), pour qu'un renvoi de la même sorte ne l'efface pas de
  l'historique.

L'éditeur ne lit dans la boîte que les fichiers `<sorte>.json` et les deux images que le
paquet nomme : ni `.git`, ni un fichier en cours d'écriture (`.part`), ni le `README.md`.
Un fichier qui n'est pas un paquet, d'une version inconnue ou qui ne porte pas le nom de sa
sorte est mis de côté avec la raison. Une recette de plus de 200 pièces ou de coût
supérieur à 3 000 est arrêtée à la dernière pièce qui tient, et l'encadré le dit. Pour que
l'objet vaille pour tous : « Partager sur le site » dans l'atelier, comme toute recette.

## La médiathèque (partagée avec phlov)

Les photos et vidéos géolocalisées de l'auteur forment **une seule médiathèque** pour cet
éditeur et pour l'éditeur de phlov : le dossier `phlov-footage` de l'ordinateur (dépôt privé),
une fiche par photo ou vidéo dans `geomedia/items/` (où, quand, publiable, monument ; jamais
de pixels), les originaux à côté (`geomedia/README.md` dans ce dépôt).

- **Ouvrir la médiathèque…** (onglet Photos) : Chrome demande une fois l'accès au dossier
  `phlov-footage` ; l'éditeur s'en souvient (aux visites suivantes, au plus un clic sur
  « Rouvrir la médiathèque » quand Chrome redemande l'autorisation). Sur la carte, un point
  bleu par photo (vert : publiable), le trajet de chaque vidéo en pointillé violet.
- **Prendre les photos près du tracé** : les photos de la médiathèque à moins de la distance
  admise du parcours entrent dans le circuit, avec leur fiche.
- Une photo **importée du disque** pendant que la médiathèque est ouverte y est rangée
  aussi : l'original sous `geomedia/photos/<jour de prise>/`, sa fiche à côté des autres.
  phlov la voit donc comme ses propres photos.
- **publiable** (une case par photo, décochée par défaut) : seules les photos cochées
  partent avec le circuit envoyé au catalogue public ; le fichier téléchargé, lui, les garde
  toutes. La case est écrite dans la fiche, pour les deux éditeurs. Une vidéo, ou ce qui en
  est tiré, n'est jamais publiable.
- Une photo marquée « Monument » l'est dans sa fiche (`monument`) : l'éditeur de phlov sait
  aussi qu'un monument se dresse là.

Sur la carte, **chaque monument connu** se voit à sa place : la vignette de son modèle dans
un cadre (violet : modélisé, orange : à modéliser) avec son nom dessous, son emprise au sol
à sa vraie taille en pointillé et une flèche vers sa face avant ; posé sur le circuit, il
garde ce cadre parmi les objets. **Une photo qui montre un monument** (marquée « Monument »,
ou dont la fiche le nomme) est reliée à lui par un pointillé violet, et sa bulle montre le
modèle ; un clic sur le monument montre son modèle et les photos qui le montrent.

## Les monuments

L'éditeur **se souvient des monuments** et les pose tout seul. Quand un parcours passe à
moins de 150 m réels d'un monument qu'il connaît, le monument apparaît parmi les objets
du circuit, à sa place et tourné comme il l'est (un message le dit). Un clic droit dessus
le retire de ce circuit, et il y reste retiré (« Remettre » dans l'onglet Photos le fait
revenir) ; il revient sur les autres circuits qui passent là.

**Un monument sur une photo** : dans l'onglet Photos, choisir « Monument » dans la liste de
la photo. L'éditeur pose un **monument en attente de modèle** (« Monument (modèle à
venir) » : un socle et une statue bâchée) à côté de la route, devant l'appareil quand la
photo dit où il regardait ; le glisser là où le monument se dresse, le tourner (sa flèche :
sa face avant). L'éditeur s'en souvient sur cet ordinateur (clé
`circuit-editor.monuments`) : un autre circuit qui passe là l'aura aussi. L'encadré
« Monuments » de l'onglet Photos les compte et liste ceux qui sont près du tracé ; sur la
carte, un rond violet marque chaque monument modélisé, un rond orange chaque monument à
modéliser.

**Le modèle**, lui, se fait dans le jeu : l'éditeur ne sait pas faire un modèle 3D d'une
photo. Le circuit (fichier téléchargé ou envoyé) porte la photo marquée « Monument » et
l'objet en attente là où l'auteur l'a mis ; `node photos-brief.mjs <fichier>` les range
dans « Monuments à modéliser ». Le monument devient un objet de la bibliothèque de 3D Buggy
(`src/art/props/landmark_props.gd`), la bibliothèque est refaite
(`tools/object_library.gd`) et une ligne s'ajoute à [`landmarks.js`](landmarks.js) (où il
se dresse, sa sorte, son cap ; [`FORMAT.md`](FORMAT.md), « Monuments »). Dès lors, tout
circuit qui passe là l'a : un monument en attente à moins de 40 m est remplacé par son
modèle la prochaine fois que le circuit est ouvert ; un circuit déjà publié l'a quand on le
rouvre et le renvoie.

Le premier : la statue équestre du bord de rivière à Kampot (photo du 1er décembre 2026,
nœud OpenStreetMap 6612806308).

**Un monument venu de Chantrea 3D Factory** (« Arrivés de la Factory », onglet Objets) a
pour modèle une **recette**, pas un objet du jeu : il se joue sans attendre une version du
jeu. Pris, il est gardé sur cet ordinateur (clé `circuit-editor.landmarks`) avec son nom et
l'origine de sa place, compté parmi les monuments connus et posé tout seul comme les
autres ; l'encadré « Monuments » le liste même loin du tracé. « Ligne pour landmarks.js »
donne la ligne à ajouter au fichier du site, une fois sa recette partagée (« Partager sur le
site ») : dès lors il vaut pour tous. « Oublier » l'enlève de cet ordinateur (sa recette
reste dans la bibliothèque). À identifiant égal, la ligne de `landmarks.js` l'emporte.

**Un monument ne reste pas sur la chaussée.** Le monde du jeu est plus petit que le vrai
(2,5 fois, à l'échelle par défaut) et sa route plus large que la vraie (11 m de jeu, soit
27,5 m réels) : un monument d'un îlot de carrefour, à quelques mètres de la rue, tomberait
en plein sur la route du jeu. Quand la chaussée ne laisse pas 1,5 m de jeu de bas-côté à un
monument modélisé qu'il pose, l'éditeur le range à la place libre la plus proche, droit hors
de la route (jusqu'à 45 m réels de sa place ; pour un monument tourné « vers la route », le
cap est repris là où il arrive), et le dit : un message, puis dans l'encadré « Monuments »
« Posé à 15,2 m de sa place, au bord de la chaussée ». Sa place connue (celle de
`landmarks.js`, d'OpenStreetMap) ne change pas : seul l'objet de ce circuit est rangé. Il
suit le tracé tant que l'auteur n'y touche pas (un point déplacé, la route élargie : il se
range de nouveau) ; déplacé à la main, il reste où l'auteur l'a mis, y compris sur la
route, et la liste le dit alors (« Sur la chaussée du jeu », avec « Écarter de la route »).
Un objet de la sorte du monument à moins de 60 m réels de sa place est ce monument : il
n'est pas posé une seconde fois. Les monuments en attente de modèle et les objets posés à
la main ne sont jamais rangés.

### Recaler un monument sur OpenStreetMap

Le GPS d'un téléphone place un monument à quelques mètres près, parfois de l'autre côté de
la route. **« Recaler sur OpenStreetMap »** (dans la liste des monuments, et dans la bulle
d'un monument sur la carte) cherche l'élément qui se dresse là, par les règles de Chantrea
3D Factory (`processing/geolocation.py`, `processing/osm_snap.py`), au chiffre près :

- **La place de départ et sa précision.** Pour un paquet de la Factory : son GPS et
  l'incertitude qu'elle donne. Pour un monument à modéliser dont les photos sont prises
  autour de lui (deux places distinctes au moins) : la moyenne des places distinctes, à
  6 décimales, et pour incertitude la plus éloignée d'entre elles, 5 m au moins. Une photo
  seule est prise de la route : la place est alors celle où l'auteur a posé le monument,
  sûre à la distance entre les deux. Sinon : la place du monument, à 5 m près.
- **La question à Overpass** : dans un rayon de l'incertitude + 25 m, les éléments
  `junction=roundabout`, `junction=circular`, `highway=mini_roundabout`,
  `historic=monument`, `historic=memorial`, `memorial=statue`, `historic=statue`,
  `tourism=artwork`, `amenity=fountain`, `man_made=obelisk`, `man_made=monument`,
  `amenity=place_of_worship`. Le texte de la requête est celui de la Factory, mot pour mot.
- **L'ordre** : la distance (distance plane, arrondie à 0,1 m ; le centre d'un rond-point
  est la moyenne de ses points), puis le rang de l'étiquette dans la liste ci-dessus, puis
  nœud avant chemin avant relation, puis le plus petit identifiant.
- **Le choix** : le plus proche est pris tout seul **seulement s'il est dans
  l'incertitude** ; sinon la place est gardée et les candidats (12 au plus) sont montrés,
  dans la liste et sur la carte, avec leur distance. L'auteur peut toujours en prendre un
  autre, « Revenir à la place d'avant », ou déplacer le monument à la main.

Recalé, le monument garde son élément (`osm`) et prend son nom d'OpenStreetMap (`name:fr`,
sinon `name:en`, sinon `name` ; le nom khmer est gardé à part) ; son cap ne change pas.
Un monument à modéliser est déplacé avec l'objet qui le tient sur le circuit ; un monument
de `landmarks.js` sans `osm` ne bouge pas ici : l'éditeur propose sa ligne corrigée. Ce
qu'OpenStreetMap a donné est gardé sur cet ordinateur (clé `circuit-editor.monument-osm`).

## Mes circuits

L'onglet « Envoi » garde une liste de circuits sur l'ordinateur, dans la même base
IndexedDB que les routes (`circuit-editor`, table `circuits`). Chaque circuit y est rangé
sous son identifiant, avec ce qu'il faut pour le retrouver tel quel : points de passage,
réglages, zones de ses routes, altitudes reçues.

- « **Garder ce circuit** » range le tracé en cours (il lui faut un nom). Un tracé
  incomplet se garde aussi. Un circuit **téléchargé, copié ou envoyé** entre dans la liste
  sans qu'on le demande. Garder sous un identifiant déjà pris remplace l'ancien.
- Un **clic sur un circuit** le rouvre : le formulaire, les points, les routes gardées et le
  relief reviennent sans rien demander à Overpass ni à Open-Meteo, et le circuit a le même
  hash. Si le tracé en cours n'est pas dans la liste tel qu'il est, l'éditeur demande
  d'abord confirmation, car il va être remplacé.
- La **corbeille** retire un circuit de la liste, après confirmation. Les fichiers déjà
  téléchargés ou envoyés ne sont pas touchés.
- « **Nouveau circuit** » vide le tracé, le nom et l'identifiant ; la carte, les routes
  chargées et les autres réglages restent.

Après « Ouvrir… », « Reprendre » ou un clic dans la liste, l'identifiant continue de suivre
le nom tant qu'il en est la forme simplifiée : renommer un circuit pour en faire un autre
lui donne donc un autre identifiant, et ne remplace pas le premier dans les jeux. Un
identifiant tapé à la main, lui, ne bouge plus.

## Les routes gardées

Les réponses d'Overpass sont gardées sur l'ordinateur, dans la base IndexedDB
`circuit-editor` du navigateur : une par zone chargée, les 24 plus récentes. Elles servent
à ne pas redemander à un serveur bénévole, qui met de dix secondes à une minute à répondre,
ce que l'on a déjà.

| Geste | Ce qui se passe |
|---|---|
| « Reprendre » un tracé en cours | Toutes les zones sur lesquelles il a été dessiné reviennent de l'ordinateur, quel que soit leur âge : la carte est celle qu'on a quittée. Si l'une manque, les routes du cadre du parcours sont demandées à Overpass. |
| « Ouvrir… » un fichier | Si une zone gardée depuis moins de 30 jours contient le parcours, elle sert ; sinon Overpass. |
| « Charger les routes de la zone » | Si une zone gardée depuis moins de 30 jours contient la vue et n'a pas encore été chargée pendant cette visite, elle sert, et l'éditeur dit de quel jour elle date. Un nouveau clic interroge OpenStreetMap. |

Mesuré le 27 novembre 2026 sur le tour de la colline de Kep, la page ouverte depuis le
disque : reprendre le tracé prend 0,4 s avec les routes gardées, contre 34 s en les
demandant à Overpass ; aucune requête ne part, et le circuit a le même hash.

L'onglet « Tracé » dit combien de zones sont gardées, et « Les oublier » les efface toutes.
Redemander une zone ajoute les routes nouvelles ; celles qui sont déjà sur la carte n'y sont
pas remplacées pendant la visite, la réponse fraîche servira à la suivante. Comme le tracé
en cours, ces routes appartiennent au navigateur et à l'adresse de la page.

## Le lissage du relief

Le relief vient d'un modèle de surface dont une case fait 90 m : le long d'une route, il
donne aussi le versant d'à côté, la cime des arbres, les toits, et le niveau de l'eau sous
un pont. « Lissage du relief » (onglet « Relief ») choisit ce que l'éditeur en garde.

| Choix | Ce qui est fait |
|---|---|
| **Normal (90 m)** | Moyenne glissante sur 90 m. C'est le réglage de toujours : un fichier fait avec lui est identique, hash compris, à ce qu'il était. |
| **Fort (300 m)** | Les bosses de moins de 300 m de long sont retirées, puis les creux de moins de 300 m, puis moyenne sur 300 m. |
| **Très fort (600 m)** | La même chose sur 600 m. |

Les bosses passent avant les creux parce qu'un modèle de surface se trompe vers le haut, et
pour que deux fausses bosses voisines ne soient pas prises pour une colline. Ce qui est plus
long que la fenêtre reste en place ; une vraie côte perd à son sommet ce que la route gagne
sur la dernière demi-fenêtre (6 m pour une colline de 60 m longue de 1,5 km, en « Fort »).

Mesuré le 27 novembre 2026 sur de vraies réponses d'Open-Meteo :

| Parcours | Normal | Fort | Très fort |
|---|---|---|---|
| Tour de la colline de Kep, 20,9 km de routes au niveau de la mer ou presque | 198 m de dénivelé positif ; 33 m à la pointe de Kep, où la route longe la mer au pied du versant | 44 m ; 9 m à la pointe | 32 m ; 7 m à la pointe |
| Montée au Bokor par les pistes, 17,5 km, d'environ 50 m à 1 000 m | 1 318 m de dénivelé positif | 1 055 m | 1 012 m |

Les altitudes de Kep sont dans `test/fixtures/kep-loop.elevations.json`, et un test vérifie
ces chiffres. Le choix est écrit dans le champ `editor` du fichier, pour « Ouvrir… ».

## Services utilisés

L'éditeur n'a pas de serveur à lui. Il parle depuis le navigateur à des services publics,
chacun avec ses conditions.

| Service | Usage | Conditions |
|---|---|---|
| **OpenStreetMap** (données) | Les routes, donc tout circuit publié. | Licence [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Mention obligatoire : « © OpenStreetMap contributors ». Elle est affichée sur la carte et écrite dans le champ `attribution` de chaque circuit, que les jeux montrent à l'écran de chargement. Un circuit est une donnée dérivée d'OSM : il reste sous ODbL. |
| **Tuiles OSM** `tile.openstreetmap.org` | Fond « Plan ». | [Politique d'usage des tuiles](https://operations.osmfoundation.org/policies/tiles/) : usage interactif modéré, mention visible, en-tête `Referer` d'un site ou `User-Agent` d'une application. **L'éditeur installé** (page lue depuis le disque, sans `Referer`) recevait à la place de chaque image « 403 Access blocked » : il les prend donc à son relais `tuiles-osm.py`, lancé par `editeur-circuits` sur `127.0.0.1:47815`, qui les demande sous le nom de l'éditeur, deux à la fois au plus, et les garde sept jours dans `~/.cache/editeur-circuits/tiles` (400 Mo au plus). Si le relais ne répond pas, une image est redemandée une fois, puis prise chez OpenStreetMap. La page en ligne, elle, les prend chez OpenStreetMap. |
| **Esri World Imagery** | Fond « Satellite ». | Conditions d'Esri ; mention affichée sur la carte. Sert à regarder, pas à tracer : les routes viennent d'OSM. |
| **OpenTopoMap** | Fond « Relief ». | Tuiles sous CC-BY-SA, mention affichée. |
| **Overpass API** | « Charger les routes de la zone », et « Recaler sur OpenStreetMap » pour un monument (une requête par clic, dans un rayon de quelques dizaines de mètres). | Service bénévole : une requête par clic, zone bornée à 1 500 km², jamais de requête automatique, et ce qui a déjà été reçu est gardé sur l'ordinateur plutôt que redemandé. Voir les serveurs plus bas. |
| **Nominatim** `nominatim.openstreetmap.org` | La recherche de lieu. | [Politique d'usage](https://operations.osmfoundation.org/policies/nominatim/) : une requête par seconde au plus, pas d'autocomplétion. L'éditeur ne cherche que sur **Entrée**, et jamais plus d'une fois par seconde. |
| **Open-Meteo** `api.open-meteo.com/v1/elevation` | Le relief (Copernicus DEM GLO-90). | Voir l'encadré. 100 coordonnées par requête au plus, et **600 altitudes par minute** pour une même connexion : chaque coordonnée compte pour un appel (en-têtes `x-ratelimit-*`, mesuré le 27 novembre 2026). L'éditeur envoie les requêtes l'une après l'autre, ne redemande jamais une altitude déjà reçue (gardées sur l'ordinateur d'une visite à l'autre), et quand l'API répond 429 il attend le délai qu'elle indique (`retry-after`). |
| **cdnjs** | Leaflet 1.9.4. | Fichiers épinglés par leur empreinte SRI (ci-dessous). |
| **Overture Maps** `tiles.overturemaps.org` | Le décor du lieu réel, à l'export (bâtiments, eau, sol). | Données ODbL (OpenStreetMap, Microsoft ML Buildings) et CC BY 4.0 (ESA WorldCover) : la mention est écrite dans `scenery.source`. Archives publiques lues par requêtes « Range », sans clé. |
| **jsDelivr** | Le décodeur des photos HEIC, libheif-js 1.23.5 (libheif en WebAssembly, LGPL-3.0, 2 Mo). | Chargé seulement quand une photo HEIC est importée, épinglé par son empreinte SRI (ci-dessous). |
| **API GitHub** | « Envoyer au jeu », « Circuits publiés », « Retirer », « Mettre à jour les circuits publiés », et « Partager sur le site » de l'atelier d'objets. | Seulement avec le jeton de l'utilisateur, seulement sur `tracks/` du dépôt du site. |
| **Le site lui-même** `stefan-cambodia.github.io/tracks/objects.json` | La bibliothèque partagée des objets faits de données, lue une fois à l'ouverture. | Un fichier public du site, sans jeton ; absent, la bibliothèque partagée est vide. |

> **Open-Meteo est gratuit pour un usage non commercial.** Les deux jeux sont gratuits
> aujourd'hui. Si l'un d'eux devenait payant, ce point serait à revoir : offre commerciale
> d'Open-Meteo, ou une autre source de relief.

Le relief vient d'un modèle de **surface** à 90 m (Copernicus GLO-90), servi au mètre près :
la canopée et les bâtiments y font des bosses qui n'existent pas sur la route. À Angkor, le
Petit Circuit, plat en réalité, y gagne ainsi environ 270 m de dénivelé positif. L'éditeur
le dit dans l'onglet « Relief ».

### Serveurs Overpass

L'éditeur interroge les serveurs dans cet ordre et passe au suivant sur une erreur, un
refus (429, 502, 503, 504) ou une attente de plus de 25 s (75 s pour le dernier). Il
recommence ensuite par celui qui a répondu, y compris à la visite suivante (il le garde
dans le navigateur, clé `circuit-editor.overpass`).

Quand tous échouent sur une zone (pas de réponse à temps, surcharge, ou un serveur à court
de temps ou de mémoire), l'éditeur la charge **en quatre quarts**, et ceux-ci en quarts à
leur tour s'il le faut, jusqu'à 0,5 km² environ : un serveur chargé qui renonce à une
ville répond souvent pour un quartier. Chaque quart est gardé et encadré de pointillés
à part ; ce qui a été chargé reste. Si le premier quart échoue aussi, ce sont les
serveurs qui sont en panne et non la zone qui est trop grande : l'éditeur s'arrête là
et le dit. C'est ce qu'il a fallu faire à la main le 28 novembre 2026 au soir pour
Otres Beach → Victory Hill (Sihanoukville, 63 km²) : la zone entière échouait partout,
des cadres de 7 km² passaient en 2 à 3 minutes chacun.

Vérifié le 26 novembre 2026, avec de vraies requêtes `way[highway]` sur Angkor
(`curl`, en-tête `Origin` pour lire les en-têtes CORS, puis depuis un navigateur) :

| Serveur | Résultat |
|---|---|
| `https://overpass-api.de/api/interpreter` (instance principale) | Répond 200 avec `access-control-allow-origin: *` et les bonnes données, mais lentement ce jour-là (57 s et 107 s) ; deux fois 502 « server at capacity » ; une fois sans réponse en 45 s depuis le navigateur. |
| `https://maps.mail.ru/osm/tools/overpass/api/interpreter` | 200 avec `access-control-allow-origin: *`, en 7 à 27 s ; un 504 isolé. C'est lui qui a servi le navigateur quand le premier tardait. |
| `https://overpass.openstreetmap.fr/api/interpreter` | 200 avec `access-control-allow-origin: *`, en 5 et 23 s. |

Les trois ont renvoyé les mêmes données. Écartés : `overpass.private.coffee` et
`overpass.kumi.systems` (aucune réponse en 40 s), `overpass.osm.ch` (ne couvre que la Suisse).

Revérifié le 27 novembre 2026 au soir sur Kampot : `overpass-api.de` répond 200 à un
navigateur (mais 406 à `curl` sans en-tête `User-Agent` de navigateur) et une fois 502
depuis l'éditeur, `maps.mail.ru` répond (200 en 11 s, un 504), **`overpass.openstreetmap.fr`
refuse désormais** (403 « This service is only available to white-listed usages », sans
en-tête CORS : le navigateur n'y voit qu'une erreur de connexion). `overpass.private.coffee`
et `overpass.kumi.systems` ne répondent toujours pas. Le troisième serveur reste dans la
liste en attendant mieux ; quand les deux premiers échouent, le message « Connexion
impossible » vient de lui.

### Leaflet, le décodeur HEIC et leurs empreintes SRI

```
https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js
  sha512-puJW3E/qXDqYp9IfhAI54BJEaWIfloJ7JWs7OeD5i6ruC9JZL1gERT1wjtwXFlh7CjE7ZJ+/vcRZRkIYIb6p4g==
https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css
  sha512-h9FcoyWjHcOcmEVkxOfTLnmZFWIH0iZhZT1H2TbOq55xssQGEJHEaIm+PgoUaZbRvQTNTluNOEfb1ZRy6D3BOw==
```

Elles ont été calculées sur les fichiers téléchargés
(`openssl dgst -sha512 -binary leaflet.min.js | openssl base64 -A`) et sont égales à celles
que publie cdnjs (`https://api.cdnjs.com/libraries/leaflet/1.9.4?fields=sri`).

Le décodeur HEIC, chargé par la page seulement quand il sert :

```
https://cdn.jsdelivr.net/npm/libheif-js@1.23.5/libheif-wasm/libheif-bundle.js
  sha512-mvcRkE7mf1NkKszQkZ4N7sEeGMKFJcOe/3/j0Cddu+I6CdUx5P+32P1yjL7G12xd0gio1uqlc6Riye9+65NhDg==
```

calculée de même sur le fichier téléchargé, dont le sha256 est celui que publie jsDelivr
(`https://data.jsdelivr.com/v1/packages/npm/libheif-js@1.23.5`). Le test de
bout en bout charge la page dans un navigateur, qui refuserait un fichier dont l'empreinte
ne correspond pas.

## Publication

« Envoyer au jeu » fait un commit sur `main`. Le fichier est alors lisible à deux adresses.

| | `raw.githubusercontent.com/stefan-cambodia/stefan-cambodia.github.io/main/tracks/…` | `stefan-cambodia.github.io/tracks/…` |
|---|---|---|
| Disponible | dès le commit | après la construction de GitHub Pages |
| `cache-control` | `max-age=300` | `max-age=600` |
| `access-control-allow-origin` | `*` | `*` |
| `ETag`, requête conditionnelle | oui : `If-None-Match` répond 304 | oui : `If-None-Match` répond 304 |

**Mesuré le 30 novembre 2026**, avec un vrai « Envoyer au jeu » puis un vrai « Retirer »
depuis l'éditeur publié (circuit d'essai `essai-retrait`), en interrogeant le catalogue
toutes les 10 s depuis avant l'envoi (caches chauds, comme un téléphone qui vient de le
lire ; `measure-publish-delay.mjs`) :

| Délai jusqu'au nouveau catalogue | `raw.githubusercontent.com` | GitHub Pages |
|---|---|---|
| après l'envoi (le circuit apparaît) | 311 s | 67 s |
| après le retrait (le circuit disparaît) | 305 s | 64 s |

L'API de GitHub a accepté l'envoi en 12 s (fichier puis catalogue) et le retrait en 6 s.
Sur le téléphone (3D Buggy, « Circuits perso → Actualiser »), « Otres Beach → Victory
Hill », envoyé le même jour, est apparu sous « En ligne », s'est téléchargé et s'est
construit en 1,1 s. Les jeux lisant `raw` d'abord, un circuit envoyé y paraît au bout de
5 minutes au plus ; la copie Pages est plus rapide après un envoi, mais plus lente à
servir un catalogue resté en cache (`max-age=600`).

**Choix** : les jeux lisent d'abord
`https://raw.githubusercontent.com/stefan-cambodia/stefan-cambodia.github.io/main/tracks/index.json`,
et se rabattent sur `https://stefan-cambodia.github.io/tracks/index.json` si la première
adresse ne répond pas. Les circuits se lisent au même endroit que le catalogue qui les cite.
Raison : la première adresse n'attend pas la construction du site et son cache est deux
fois plus court.

**Une chaîne de requête ne contourne pas le cache.** Sur les deux hôtes, une adresse
suivie de `?cb=…` reçoit la même réponse en cache que l'adresse nue : même requête à
l'origine (`x-github-request-id` identique), `x-cache: HIT`, et sur Pages un `age` qui
continue de croître. Vérifié le 26 novembre 2026 sur des fichiers existants, cache froid,
dans les deux ordres. Les jeux n'ont donc rien à gagner à ajouter un paramètre : après un
envoi, il faut attendre que l'entrée du cache expire. Une réponse 404 (fichier pas encore
publié) est elle aussi servie depuis le cache.

**Mesuré pour une première publication** (27 novembre 2026) : le catalogue est arrivé sur
`main` à 05:13:21 UTC, et les deux adresses, qui répondaient 404 juste avant, l'ont montré
moins d'une minute après (vu au contrôle de 05:14:11, un contrôle toutes les 10 s),
construction de GitHub Pages comprise.

**Reste à mesurer : la mise à jour d'un catalogue déjà publié**, le cas de chaque « Envoyer
au jeu » à partir de maintenant. Le cache peut y retenir l'ancienne version : d'après les
en-têtes, au plus 5 minutes sur la première adresse et 10 minutes plus la construction sur
la seconde. Pour mesurer, au prochain envoi :

```sh
# À lancer AVANT l'envoi : le script garde les caches chauds, comme un téléphone
# qui viendrait de lire le catalogue. --expect-substring : le hash du circuit envoyé.
node tools/circuit-editor/measure-publish-delay.mjs tracks/index.json --expect-substring=<hash>

# Ce que chaque hôte met en cache aujourd'hui, et la preuve pour « ?cb= » :
node tools/circuit-editor/measure-publish-delay.mjs tracks/index.json --once
```

Le script interroge les deux adresses, avec et sans `?cb=`, et affiche quand chacune montre
le nouveau contenu. `--since=<date ISO de l'envoi>` compte les délais depuis l'envoi plutôt
que depuis le lancement.

## Tests

```sh
node --test tools/circuit-editor/test/                 # 229 tests, sans dépendance (essayé avec Node 26)
python3 tools/circuit-editor/test/e2e_playwright.py    # un navigateur, réseau simulé
node tools/circuit-editor/test/make-fixtures.mjs       # réécrit les fichiers d'exemple
```

Les fonctions de calcul (graphe, routage, rééchantillonnage, relief, export, hash) sont
dans le bloc `core` de `index.html` : du code pur, sans DOM ni réseau. Les tests Node
extraient ce bloc et l'évaluent dans un contexte `node:vm` vide.

| Fichier | Ce qu'il vérifie |
|---|---|
| `hash.test.mjs` | Le SHA-256 en JavaScript pur contre `node:crypto`, la forme canonique écrite à la main sur un petit circuit, ce que le hash couvre ou non. |
| `geodesy.test.mjs` | WGS84, ECEF, le plan tangent et son inverse. |
| `graph.test.mjs` | Pas de demi-tour à un point de passage (un étang dont le tour revenait sur ses pas, une impasse, un carrefour, deux points sur un segment) ; la lecture d'Overpass, la fusion par identifiant OSM, les classes exclues, l'index en grille contre un parcours complet, Dijkstra contre une version naïve, les longueurs partielles, deux points sur le même segment, les classes interdites, le cache des tronçons. |
| `export.test.mjs` | La fermeture de la boucle, la régularité de l'espacement, les longueurs, le schéma, les règles du format (indices croissants et bornés, écarts, pentes, point 0 à l'origine), largeurs et surfaces, checkpoints, portes, relief, lissage du relief (cas construit, et vraies altitudes de Kep), limite de 20 000 points, avertissements, réouverture à hash identique, catalogue. |
| `photos.test.mjs` | La lecture de la position GPS dans l'Exif (les deux ordres d'octets, les quatre hémisphères, altitude, date, direction, bloc après un premier segment, minutes absentes), les refus (sans Exif, sans GPS, position nulle, pas un JPEG), un fichier coupé à chaque octet ou abîmé octet par octet sans jamais planter ; la place d'une photo au bord du parcours, le côté selon le sens, l'écart admis, la limite de 24, le hash inchangé, la relecture d'un fichier, le tracé en cours sans les images ; les lieux et les rôles (ordre de prise de vue, choix à la main, relecture), l'angle de la boussole avec la route ; les archives zip (écrite par le `zipfile` de Python, ZIP64, coupée ou abîmée sans planter) ; la position d'une photo HEIC, métadonnées avant ou après l'image, et un HEIC abîmé octet par octet sans planter ; la fiche de `photos-brief.mjs`. |
| `scenery.test.mjs` | Le décor : les identifiants de tuile PMTiles contre le code de la spécification, une archive avec et sans répertoire feuille, les tuiles vectorielles (propriétés de chaque type, anneaux fermés, tuile coupée refusée), le plus petit rectangle d'un bâtiment, le décor d'une boucle (bâtiments gardés ou écartés, un bâtiment coupé par deux tuiles recollé, couverture par ordre d'affichage, usage bâti, étang et son île), la vérification d'un décor abîmé. |
| `objects.test.mjs` | Les objets posés : leur place dans le repère des points (arrondis, cap, taille), les objets refusés, ce que la vérification du champ refuse, la réouverture au même endroit, l'emprise et la flèche selon le cap (contre la rotation de Godot), le tracé en cours, la bibliothèque (identifiants valides et uniques, familles nommées, vignettes dans l'ordre, pas de mobilier de course), un circuit avec objets : même hash que sans, schéma, écriture et relecture, champ abîmé signalé sans rendre le fichier illisible. |
| `monuments.test.mjs` | Les monuments : `landmarks.js` lisible, un monument posé une fois sur un parcours qui passe à moins de 150 m, retiré par l'auteur, en attente de modèle puis remplacé par son modèle ; un objet de sa sorte près de lui est le monument (le plus proche, chaque objet pour un seul) ; la place que la chaussée du jeu laisse à un objet (taille, cap, étirement, route étroite, boucle), un monument sur la chaussée rangé droit hors de la route par le plus court, au même endroit à chaque fois, dans l'angle de deux routes, sans place libre à portée, avec son cap repris là où il arrive ; la médiathèque et les demandes d'amélioration. |
| `recipes.test.mjs` | Les objets faits de données : une pièce nettoyée comme le fichier l'écrit et refusée hors bornes, le coût, une recette arrêtée à la dernière pièce qui tient, chaque forme dans sa boîte (un cylindre à 4 faces est sa boîte, un cône finit en pointe, la sphère est l'ellipsoïde inscrit), les normales vers l'extérieur, les rotations (autour du centre de la base, Ry · Rx · Rz, main droite), le maillage et ses couleurs, la ligne de bibliothèque, les obstacles (pièces basses, les plus larges d'abord, seize au plus, la capsule le long du grand côté), le champ `recipes` du fichier (seulement les recettes des objets posés, le schéma), la bibliothèque partagée (la plus récente gagne, une pièce par ligne) et celle du site même (`tracks/objects.json` telle que l'éditeur l'écrit). **Contre le jeu** : pour les recettes d'exemple (`fixtures/recipes-sample.json`), le coût, les triangles, les dimensions de chaque pièce, les obstacles et les couleurs principales sont ceux que 3D Buggy construit (`fixtures/recipes-sample.game.json`, écrit par son `tools/recipe_check.gd` ; à refaire quand une forme change). |
| `snap.test.mjs` | La place d'un monument : les cinq cas partagés de Chantrea 3D Factory (`fixtures/geo/`, copies de ses `tests/cases/geo/`) donnent au chiffre près sa position GPS, le texte de sa requête Overpass, ses candidats dans son ordre et son choix automatique ; la moyenne compensée des positions, la distance plane, le centre d'un chemin, les noms. |
| `packets.test.mjs` | Les paquets de la Factory : un paquet lu avec ou sans monument, ce qui est refusé et pourquoi, une place illisible, une recette trop longue arrêtée à 200 pièces ; l'état réécrit dans le texte même de la Factory (seules `status` et `taken` changent, les nombres gardent leur écriture, retour à l'original) ; un monument gardé sur l'ordinateur et sa ligne pour `landmarks.js`. |
| `update.test.mjs` | Les circuits publiés mis à jour : une recette plus récente remplace celle du fichier et rien d'autre ne bouge (une seule ligne du texte, même hash, ordre des sortes gardé) ; jamais une plus ancienne, la même, une de même date ou sans date ; seulement les sortes demandées ; ce qui n'est pas un circuit avec recettes laissé tel quel ; le catalogue, où seules ces lignes prennent la nouvelle date. |
| `gps.test.mjs` | Les tracés GPS : le GeoJSON (les lignes d'une collection l'une après l'autre, ses points laissés, une géométrie seule) et le GPX (les points de trace, les attributs dans les deux ordres, son nom, les points de route à défaut), ce qui n'est pas un tracé et pourquoi ; sur des routes faites à la main, une boucle enregistrée qui revient en boucle par quelques points, un aller-retour dans une impasse laissé de côté (au milieu, ou au départ et à l'arrivée), un vrai lacet gardé, un coin coupé à travers champs trouvé hors des routes, un point posé après un coin retiré (sans lui, 34 m d'aller-retour), une route à deux chaussées sans zigzag, une spéciale forcée, un trajet loin de toute route ; sur les routes d'Angkor, la boucle et la spéciale d'exemple enregistrées avec quelques mètres d'erreur qui reviennent telles quelles. Jamais une vraie trace : le site est public. |
| `roundabouts.test.mjs` | Les ronds-points, sur les routes de Kep (Overpass, 16 déc.) : les deux du parcours dans le fichier, le parcours qui tourne autour de chaque île dans le sens de la circulation sans jamais passer dessus, la case décochée qui donne un fichier sans le champ ni la ligne du hash, une île à la taille d'un monument de 16 m et le monument mis au centre, un rond-point hors bornes refusé. |
| `jumps.test.mjs` | Les portes et tremplins posés à la main : chacun au point du tracé le plus proche, dans l'ordre de la course, la ligne `jumps=` du hash seulement quand le champ est là (le fichier d'exemple garde son hash), « Aucun » qui est une liste vide, les marques trop loin, trop près du départ ou d'un autre tremplin écartées et dites, les portes à la main qui remplacent les automatiques, un ancien tracé en cours sans portes qui reste sans portes, la vérification qui refuse des tremplins dans le désordre ou hors du tracé. |
| `draft.test.mjs` | Le tracé en cours : il revient tel qu'il a été écrit, avec les zones de ses routes, ses portes et tremplins posés à la main ; ce qui n'en est pas un est refusé, ce qui est inutilisable est écarté. Les cadres : leur clé, et si l'un contient l'autre. |
| `petit-circuit.test.mjs` | **Recette** : les points de passage du Petit Circuit des jeux, recalés et routés sur la carte d'aujourd'hui, donnent 7 089 m de jeu pour un tour à l'échelle 2,5, soit −0,15 % par rapport aux 7,1 km du circuit existant (tolérance : 3 %). Aucun point n'a dû être déplacé ; le plus éloigné de sa route en est à 50 m. |
| `property.test.mjs` | 160 parcours tirés au hasard sur les routes d'Angkor, avec des réglages et un relief au hasard (tirage à graine fixe) : tout fichier que le code accepte d'exporter respecte le schéma et les règles. |
| `fixtures.test.mjs` | Les fichiers d'exemple sont bien ceux que le code produit, le validateur de schéma refuse ce qu'il doit, la page n'appelle que Leaflet avec les bonnes empreintes et la bibliothèque des objets à côté d'elle, aucun jeton dans le dossier. |
| `e2e_playwright.py` | Dans un navigateur : charger les routes (avec un serveur Overpass en panne, puis une zone que tous refusent, chargée en quatre quarts), tracer une spéciale entre deux lieux donnés par leurs coordonnées puis l'annuler, poser quatre points, annuler, insérer, supprimer, déplacer, télécharger et valider le fichier, pointer le profil d'altitude et voir l'endroit sur la carte, changer le lissage du relief, l'envoyer à une API GitHub simulée (avec un conflit sur le catalogue), le rouvrir avec les routes gardées puis sans ; recharger une zone déjà gardée ; garder deux circuits dans « Mes circuits », passer de l'un à l'autre, en retirer un ; importer cinq fichiers (une photo près du parcours, une loin gardée en rouge, une sans position, une image PNG, un doublon), annuler l'import, resserrer l'écart admis, déposer une photo sur la carte, retrouver les photos après « Reprendre » et « Ouvrir… », importer un album en `.zip`, changer le rôle d'une photo et l'annuler, marquer une photo « Monument » (le monument en attente posé, retiré par un clic droit puis remis, remplacé par son modèle une fois modélisé, oublié quand la photo n'en est plus un), poser deux tremplins et une porte à la main sur le tracé (un clic à côté ne pose rien, un clic sur une marque la retire, Ctrl+Z la remet), montrer les objets « D'après photo », demander d'améliorer la statue avec une photo du circuit (gardée sur l'ordinateur, rangée dans la médiathèque quand elle s'ouvre, puis retirée), chercher un objet dans la bibliothèque, en poser deux sur la carte, les tourner, les agrandir, en retoucher un (plus haut, sa première couleur en bleu, annuler puis rétablir), les déplacer, les supprimer, annuler, et les retrouver dans le fichier puis après « Ouvrir… », réduire une photo de 1 600 × 1 200 à 320 × 240, décoder deux photos HEIC avec le vrai décodeur chargé depuis jsDelivr (une seule fois), lire le décor depuis deux archives Overture simulées (requêtes « Range »), le retirer, l'export quand Overture est en panne ; commencer par un album sans aucun tracé (routes chargées autour des photos, tracé proposé par leurs lieux, un seul « Annuler ») ; ouvrir un tracé GPS (un fichier sans trajet refusé avec sa raison, un GPX de la boucle d'exemple avec un aller-retour : routes chargées autour, une boucle sur les routes de la même longueur, l'aller-retour laissé de côté et dit, le nom du trajet, un seul « Annuler » ; un `.geojson` déposé sur la carte ouvert en spéciale et non pris pour des photos ; la commande du menu Fichier ; « Tout effacer » qui retire la trace) ; les menus de la barre, la recherche de commandes (Ctrl+K), la feuille des raccourcis, le nom dans la barre, l'anglais et le khmer (aucun texte resté en français, le passage d'une langue à l'autre sans perdre le tracé), les étapes cochées, masquer le panneau (P), garder avec Ctrl+S ; laisser un tracé, le reprendre à la visite suivante sans redemander ni ses routes ni ses altitudes, puis une fois les routes oubliées, l'ignorer, l'effacer ; le redessiner à une autre visite sans redemander ses altitudes ; l'attente quand Open-Meteo a donné ses 600 altitudes de la minute ; la boîte de dépôt de la Factory (ouverte depuis le menu Fichier et Ctrl+K ; un dossier du système de fichiers privé du navigateur : les paquets listés, ce qui n'en est pas un mis de côté, `.git` et `.part` jamais lus, un paquet pris puis réécrit en ne changeant que deux entrées, une recette déjà là, un refus avec sa raison, la boîte absente) et le recalage d'un monument sur OpenStreetMap (la requête de la Factory mot pour mot, recalé d'office, rien d'assez proche, un candidat pris à la main, le retour à la place d'avant, rien autour, serveurs en panne ; le monument posé tout seul sur un circuit, avec sa recette dans le fichier ; un monument dont la place est sur la chaussée du jeu rangé au bord, dit dans un message et dans la liste, suivant la route quand elle s'élargit, laissé où l'auteur le remet, « Écarter de la route », Ctrl+Z) ; les circuits publiés mis à jour en un clic (après « Prendre » : seul le circuit à la version plus ancienne proposé, son fichier puis le catalogue, rien d'autre changé, le hash juste ; une recette retouchée : deux circuits marqués dans « Circuits publiés », un bouton pour les deux ; sans jeton, rien demandé à GitHub). |

Dans `test/fixtures/` :

- `angkor-wat.overpass.json`, `angkor-petit-circuit.overpass.json.gz` : de vraies réponses
  d'Overpass, enregistrées le 26 novembre 2026 ;
- `open-meteo-sample-stage.json` : les vraies altitudes de la spéciale d'exemple ;
- `photo-base.jpg` et les `photo-*.jpg` : une petite image dessinée pour les tests, et la même avec une position GPS écrite
  par `make-fixtures.mjs` (près du parcours d'essai, loin, sans position) ;
- `photos-album.zip` : une archive écrite par le `zipfile` de Python (un dossier, deux photos,
  une copie sous un nom accentué, une image PNG), comme celle de « Tout télécharger » de
  Google Photos ; `make_album_zip.py` la réécrit ;
- `overture-buildings.pmtiles` et `overture-base.pmtiles` : deux petites archives inventées
  autour de la boucle d'essai (une maison tous les 60 m, des cultures, une forêt, un étang),
  écrites par `make-fixtures.mjs` ;
- `photo-near-2.heic` et `photo-near-2-late.heic` : `photo-near-2.jpg` encodée en HEIC par
  `heif-enc` (libheif), métadonnées avant l'image comme l'écrit un téléphone, puis après
  l'image comme dans un album téléchargé de Google Photos ; `make_heic_fixtures.py` les réécrit ;
- `kep-loop.elevations.json` : les vraies altitudes d'un tour de la colline de Kep, une tous
  les 30 m, enregistrées le 27 novembre 2026 ;
- `sample-loop.cambotrack.json`, `sample-stage.cambotrack.json` : deux circuits exportés par
  le code (une boucle plate à l'échelle 1,25 avec une piste, une spéciale avec relief), pour
  recouper le hash côté jeu ;
- `hash-vector.cambotrack.json` et `hash-vector.canonical.txt` : un circuit de douze points,
  accepté par les jeux, et son texte canonique, vérifiables à la main.

Le test de bout en bout essaie WebKit, puis le Chrome de la machine, puis le Chromium de
Playwright, et dit lequel a tourné. Leaflet y est chargé pour de bon depuis cdnjs ; tout le
reste du réseau est simulé.

## Limites connues

- **Navigateur d'ordinateur.** L'outil est conçu pour la souris et un grand écran.
- **Le tracé en cours et « Mes circuits » sont gardés dans le navigateur de cet
  ordinateur** ([Le tracé en cours](#le-tracé-en-cours), [Mes circuits](#mes-circuits)) :
  ils ne suivent pas sur un autre ordinateur, et l'historique d'annulation ne survit pas à
  la fermeture. Un fichier téléchargé se rouvre partout avec « Ouvrir… ».
- **Le routage ne connaît que la longueur**, plus une seule règle (ci-dessous). Ni sens
  uniques, ni accès privés (`access=no`), ni préférence pour les grandes routes : au besoin,
  ajouter des points.
- **Pas de demi-tour à un point de passage.** Repartir d'un point de passage par où l'on
  est arrivé coûte 500 m de plus au routage : le tracé ne fait demi-tour que si aucun autre
  chemin n'est plus court d'autant (une impasse, par exemple). La boucle tient compte aussi
  du sens de départ pour se refermer. Un point à moins de 30 m d'un carrefour n'a pas de
  sens d'arrivée : le petit aller-retour qu'il fait est retiré à l'export, comme avant. Sans
  cette règle, autour de l'étang de Kampot, la boucle revenait sur ses 334 m plutôt que
  d'en faire 345 par la rue voisine. Les fichiers déjà faits (Petit Circuit, exemples)
  donnent le même tracé qu'avant.
- **Un tracé GPS ne sait rien des sens uniques** (comme le routage) et ne garde pas un
  demi-tour sur place, même voulu : il le dit, en orange sur la carte, et un point posé à
  la main le remet. Un trajet très peu dense (une position toutes les centaines de mètres)
  coupe les virages : ses points de passage peuvent tomber sur une rue voisine, à corriger
  à la main.
- **La carte change.** Un circuit rouvert plus tard peut suivre un autre chemin si OSM a
  été modifié ; un point qui ne retrouve pas de route à moins de 40 m est signalé en rouge.
- **Relief de surface** : bosses dues au versant voisin, aux arbres et aux bâtiments, creux
  sous les ponts. « Lissage du relief » sur « Fort » retire ce qui fait moins de 300 m de long ;
  une forêt continue ou un versant longé sur un kilomètre restent dans le profil. Les tunnels
  ne sont pas pris en compte.
- **Les virages très serrés restent serrés.** Une moyenne glissante arrondit un angle droit,
  pas une épingle à 150° : l'avertissement « épingle » est là pour cela. Un demi-tour sur
  place (un aller-retour de plus de 30 m sur la même route) donne un rebroussement que
  l'éditeur signale (« demi-tour sur place »), et qu'il refuse d'exporter quand deux points
  se retrouvent à moins de 50 cm l'un de l'autre. Il ne le transforme pas en boucle de
  retournement : le tracé reste celui des routes.
- **Le relief d'un long circuit se fait attendre.** L'éditeur demande une altitude tous les
  30 m réels et Open-Meteo en donne 600 par minute : jusqu'à 18 km de vraies routes
  (7,2 km de jeu à l'échelle 2,5), le relief arrive en quelques secondes ; au-delà, il faut
  compter une minute par tranche de 18 km, soit cinq minutes pour 100 km réels. L'onglet
  « Relief » annonce l'attente et le temps restant. Les altitudes déjà reçues sont gardées
  sur cet ordinateur (IndexedDB `circuit-editor`, table `elevations`, 300 000 au plus) :
  retoucher le tracé, le redessiner un autre jour ou faire un autre circuit sur les mêmes
  routes ne redemande que le terrain nouveau. Le terrain ne bouge pas : elles n'expirent pas.
- **Overpass peut être lent ou saturé** ; l'éditeur change de serveur et le dit. Pour une zone
  déjà chargée un jour sur cet ordinateur, il n'en dépend plus
  ([Les routes gardées](#les-routes-gardées)).
- La largeur indiquée par la carte n'est utilisée que pour les ponts.
