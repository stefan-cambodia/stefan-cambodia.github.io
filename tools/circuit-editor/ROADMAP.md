# Feuille de route de l'éditeur de circuits

Ce qui est fait, ce qui vient ensuite, dans l'ordre. Le point de départ est la mission du
26 novembre 2026 (« Partie A : l'éditeur web ») ; tout ce qu'elle demandait à l'éditeur
est fait. La suite vient des demandes de Stefan depuis, et des limites écrites dans
[`README.md`](README.md) (« Limites connues »). Une étape marquée **attend Stefan** ne peut
pas avancer sans lui : un jeton, un accord pour fusionner ou publier, un essai sur le
téléphone.

## Fait

| Étape | Contenu | Où |
|---|---|---|
| 1 | Carte (OSM, satellite, relief), recherche de lieux, préréglages | `main` du site (PR #1), 27 nov. |
| 2 | Routes d'Overpass (serveur de secours), routage sur les vraies routes, boucle ou spéciale, annuler / rétablir | idem |
| 3 | Relief Open-Meteo, profil, dénivelé ; export `.cambotrack.json` avec son hash ; « Envoyer au jeu » par l'API GitHub | idem |
| 4 | Recette : le Petit Circuit refait à −0,15 % de sa longueur | idem |
| 5 | Programme de l'ordinateur (`editeur-circuits`), tracé en cours gardé, lissage du relief | branche `editor/resume` |
| 6 | Routes gardées sur l'ordinateur, profil relié à la carte, « Mes circuits » | idem |
| 7 | Photos (JPEG, HEIC, album Google Photos en `.zip`), lieux et rôles, tracé proposé à partir des photos, pas de demi-tour aux points de passage | idem |
| 8 | Décor du lieu réel (Overture Maps : bâtiments, eau, sol) écrit dans le fichier | idem |
| 9 | **Bibliothèque des objets** : les 454 objets de décor du jeu (134 de plus le 28 nov. : lieux de culte, fêtes, village et rivière, la rue, les grands bâtiments de ville, scènes de la vie, marchés, fermes, artisans, cérémonies et jeux, chargements et transports, au bord de l'eau), avec vignettes, recherche et familles ; pose à la main sur la carte, orientation, taille, déplacement, duplication, suppression ; champ `objects` du format | idem, 28 nov. ; le jeu les construit (`main` de 3D Buggy, PR #20) |
| 13 | **Poser en ligne** : une rangée droite entre deux clics, ou le long du tracé à la même distance, chaque objet face à la route ; l'objet à venir suit le pointeur ; R le tourne pendant la pose | idem, 28 nov. |
| 11 a | **Éditeur publié** : `editor/resume` fusionnée dans `main` du site (PR #2) ; la page en ligne est celle de l'ordinateur (photos, décor, objets, altitudes gardées) | `main` du site, 28 nov. |
| 12 a | **Le décor et les objets dans le jeu** : `feature/custom-scenery` fusionnée dans `main` de 3D Buggy (PR #20) | `main` de 3D Buggy, 28 nov. |
| 12 b | **Sur le téléphone** : APK de `main` de 3D Buggy (objets, krama) ; Otres Beach → Victory Hill (3,9 km de jeu, 2 288 bâtiments du lieu réel) construit en 1,2 s et couru par le pilote automatique en 150,4 s, 57,2 images par seconde en moyenne (45 au plus bas), depuis l'état thermique 0 mais avec l'écran recopié sur l'ordinateur | Galaxy A56, 29 nov. |
| 16 | **Routes chargées par quarts** quand tous les serveurs Overpass refusent une zone, le serveur qui répond retenu d'une visite à l'autre | `main` du site (PR #5), 29 nov. |
| 17 | **Spéciale entre deux lieux** : départ et arrivée par leur nom ou leurs coordonnées, routes chargées le long de la ligne qui les relie, points posés, spéciale tracée | branche `editor/next`, 29 nov. |
| 18 | **Bibliothèque plus facile** : recherche par plusieurs mots et par mots de tous les jours (fr, en, km), intertitres par famille, favoris ; vignettes refaites (le nouveau krama) | idem, 29 nov. |
| 14 | **Portes et tremplins posés à la main** : pour chacun, automatiques (ou par le jeu), à la main ou aucun ; un clic sur le tracé les pose, un clic sur la marque les retire. Champ `jumps` du format, dans le hash seulement quand il est là (un circuit fait sans ce choix garde son hash). 3D Buggy retire alors ses propres tremplins et pose ceux du fichier ; le pilote automatique les saute (2 par tour sur la boucle d'essai) | branches `editor/hand-jumps` (site) et `feature/hand-jumps` (3D Buggy), 30 nov. ; Cambodia Rally ne lit pas encore `jumps` (sa branche refuserait un fichier qui l'a) |
| 10 | **Premier envoi réel** : « Otres Beach → Victory Hill » envoyé depuis l'éditeur publié ; dans 3D Buggy sur le téléphone, il apparaît sous « En ligne », se télécharge, se construit en 1,1 s et se court. Délais mesurés (README, Publication) : 311 s sur `raw`, 67 s sur Pages | `main` du site, 30 nov. |
| 15 | **Retirer un circuit publié** : « Circuits publiés » et « Retirer » (deux fois), essayé pour de vrai sur un circuit d'essai envoyé puis retiré ; parti du catalogue en 305 s sur `raw`, 64 s sur Pages, son fichier supprimé | `main` du site (PR #9), 30 nov. |
| 19 | **Ce qui existe, revu en traçant pour de vrai** (Kep, du marché aux crabes au parc national) : la spéciale se dit « D → A » comme ses marques sur la carte (S → F en anglais) ; « Tours » grisé pour une spéciale ; une spéciale donnée par coordonnées prend le nom des lieux (Nominatim, en lettres latines d'abord hors khmer) ; l'encadré « Spéciale entre deux lieux » se ferme une fois la spéciale tracée ; un jeton en lecture seule est expliqué (403) ; les cadres des zones chargées plus discrets, à masquer depuis « Affichage » ; l'espace avant les compteurs des encadrés | branche `editor/polish`, 30 nov. |
| 20 | **Revu en traçant une boucle à la main** (Kampot, vieille ville : boucle clic par clic, objets, tremplins, photos, fichier couru dans 3D Buggy) : en posant des tremplins ou des portes, un clic sur un objet posé sur le tracé pose le tremplin (il ne choisit plus l'objet) ; « Le long du tracé » sur une route parcourue aller et retour reste entre les deux clics (400 lampadaires sur toute la boucle avant) ; l'écart automatique suit la hauteur des objets hauts et minces (un lampadaire tous les ~27 m, plus tous les 2 m) et s'affiche dans le champ ; une photo sur le tracé n'y ajoute plus de point de passage ; une épingle que la voiture ne passera pas est dite avant l'envoi | branche `editor/polish2`, 30 nov. |
| 21 | **Les monuments** : une photo marquée « Monument » pose un monument en attente de modèle, que l'éditeur retient sur l'ordinateur ; les monuments modélisés (`landmarks.js`) sont posés tout seuls sur tout circuit qui passe à moins de 150 m, et remplacent leur attente ; retirés d'un circuit, ils y restent retirés (`editor.monuments_off`). Premier modèle : la statue équestre du bord de rivière à Kampot, du lot de photos du 1er déc. | branches `editor/landmarks` (site) et `feature/landmarks` (3D Buggy), 1er déc. |
| 22 | **La médiathèque partagée avec phlov** : `phlov-footage/geomedia` (une fiche par photo ou vidéo, les originaux à côté), ouverte par l'éditeur (accès au dossier dans Chrome) ; ses photos et le trajet de ses vidéos sur la carte, les photos près du tracé prises avec leur fiche, les photos importées rangées dedans ; case « publiable » par photo (décochée par défaut) : seules les cochées partent au catalogue public ; les monuments marqués dans les fiches | branche `editor/geomedia`, 1er déc. ; phlov ne lit pas encore la médiathèque |
| 23 | **Les monuments vus pour ce qu'ils sont** : sur la carte, la vignette du modèle dans un cadre (violet modélisé, orange à modéliser), son nom, son emprise à sa vraie taille et sa face avant ; une photo qui montre un monument reliée à lui, sa bulle montre le modèle | branche `editor/monument-view`, PR #14 du site, fusionnée le 3 déc. |
| 24 | **Objets d'après photo, et « Améliorer… » pour tous** : une famille « D'après photo » en plus des autres (la photo, son jour, sa fiche dans la médiathèque : `FROM_PHOTO` de la bibliothèque du jeu), marquée sur la vignette ; tout objet (crayon de la vignette, ou objet posé) peut être demandé meilleur, avec un texte et jusqu'à six photos ; la demande est rangée dans la médiathèque (`geomedia/requests/`), la liste dit en attente ou faite | branches `editor/photo-objects` (site, PR #15) et `feature/library-photo-origin` (3D Buggy, PR #32), fusionnées le 3 déc. |
| 25 | **Les demandes reprises sans chercher** : dans 3D Buggy, `tools/model_requests.py` liste les demandes en attente de la médiathèque (`list`, `--json` pour un programme), montre une demande et écrit ses photos en JPEG (`show --out` : les originaux HEIC convertis, celles du circuit tirées de la demande), la marque faite avec ce qui a changé et le commit (`done`) ; la recette, de la demande à « faite », est dans `docs/CUSTOM_TRACKS.md` du jeu. Reste à la faire une fois de bout en bout sur une vraie demande | branche `feature/model-requests` (3D Buggy, PR #33), fusionnée le 3 déc. (**attend Stefan** : une première demande « Améliorer… ») |
| — | **La carte de l'éditeur installé** : OpenStreetMap refusait ses images à la page lue depuis le disque (« 403 Access blocked » dans chaque tuile) ; un relais sur l'ordinateur (`tuiles-osm.py`, lancé par `editeur-circuits`) les prend sous le nom de l'éditeur et les garde en cache | branche `editor/tile-relay`, 3 déc. |
| 26 | **Retoucher un objet dans l'éditeur, sans modéliste** : sur un objet posé, « Retoucher » : ses couleurs principales (jusqu'à trois, `pal` de la bibliothèque, par la surface qu'elles couvrent) et sa largeur, sa hauteur, sa profondeur à part (× 0,5 à × 2), avec un aperçu ; écrit en 6e élément de l'objet dans le fichier (hors du hash ; sans retouche, l'objet s'écrit et se construit comme avant) ; le jeu recolore le modèle et l'étire, collisions et emprise comprises (`ObjectRetouch`). Vu sur le téléphone le 3 déc. (Galaxy A56) : une maison sur pilotis retouchée y sort plus haute, le toit bleu, comme sur l'ordinateur, et la grande maison sur pilotis rouge et plus large ; le circuit d'essai construit en 0,2 s (images par seconde non mesurées) | branches `editor/object-retouch` (site, PR #17) et `feature/object-retouch` (3D Buggy, PR #34), fusionnées le 3 déc. |

## À faire, dans l'ordre

| Étape | Contenu | Terminé quand | Attend |
|---|---|---|---|
| 27 | **Des objets faits de données** : une sorte d'objet décrite par une recette (des boîtes, cylindres, cônes, sphères, toits à deux pans, chacun avec sa place, sa taille, sa couleur), que le jeu construit au chargement comme ses objets écrits en code, et que l'éditeur montre en 3D et laisse modifier ; rangée dans une bibliothèque partagée (le dépôt du site), donc nouveau monument ou objet amélioré **sans toucher au code du jeu** ni à son APK. **Fait sur l'ordinateur le 4 déc.** : l'atelier d'objets de l'éditeur (vue 3D, pièces, coût, collisions, « Enregistrer », « Partager sur le site » : `tracks/objects.json`), le champ `recipes` du fichier (hors du hash), `ObjectRecipe` dans 3D Buggy ; l'éditeur et le jeu donnent les mêmes nombres sur les recettes d'essai (coût, triangles, dimensions, obstacles, couleurs principales) ; la statue équestre de Kampot refaite en recette (156 pièces) se voit dans le jeu à côté de son modèle en code | un monument fait entièrement dans l'éditeur, posé, envoyé, couru sur le téléphone ; refait par Claude : la statue en recette, à comparer à son modèle en code | **Stefan** : le téléphone libre pour la course d'essai (il faut un APK avec `ObjectRecipe`), puis la fusion des branches `editor/object-recipes` (site) et `feature/object-recipes` (3D Buggy) |
| 28 | **Un modèle local qui propose la recette** : à partir des photos d'une demande (étape 25), un modèle de vision ouvert lancé sur l'ordinateur (par Ollama ou llama.cpp ; le plus capable du moment qui tient dans sa carte graphique) écrit une première recette (étape 27), que l'auteur corrige dans l'éditeur. Mesure d'abord : cinq objets déjà faits, recettes du modèle local contre celles de Claude, jugées côte à côte | le modèle local donne une recette acceptable après au plus quelques retouches sur trois objets sur cinq | **Stefan** : la carte graphique de l'ordinateur, l'installation |
| 11 b | **La page 3D Buggy du site** dit que l'écran « Circuits perso » existe (page suivie : règle d'historique du `CLAUDE.md` du site) | l'historique de la page 3D Buggy est régénéré | **Stefan** : accord pour changer la page publiée |

Le but des étapes 25 à 28 (demande de Stefan, 1er déc.) : que les objets se fassent et
s'améliorent depuis l'éditeur, d'abord sans code (26, 27), puis sans Claude (28). Une recette
de formes simples est bien plus à la portée d'un modèle local qu'un script du jeu ; elle
reste aussi légère pour le téléphone que les objets d'aujourd'hui.

## Laissé de côté, sauf demande

- La photogrammétrie (un maillage tiré de nombreuses photos ou d'une vidéo du lieu) : trop
  de triangles et de texture pour le téléphone sans un long nettoyage, et les vidéos ne
  quittent pas l'ordinateur ; à revoir si les recettes (27) ne suffisent pas pour un monument.

- Préférer les grandes routes au routage : un pilote de rallye veut peut-être les pistes.
- Les tunnels dans le relief, les sens uniques, les accès privés.
- Un éditeur 3D, l'éditeur sur téléphone : hors du périmètre de départ (l'éditeur est fait
  pour un ordinateur).
- Cambodia Rally : il ne reçoit pas les circuits perso pour l'instant (décision du
  27 novembre 2026), donc pas les objets posés à la main ; il a reçu les objets
  eux-mêmes et les personnages améliorés (`main` de Cambo Rally, 28 et 29 nov.).
