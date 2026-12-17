# Format `.cambotrack.json`, version 1

Contrat entre l'éditeur de circuits (`tools/circuit-editor/index.html`) et les jeux
(3D Buggy / Dustline Rally et Cambodia Rally, module `res://custom_tracks/`).
Le schéma JSON de référence est `cambotrack.schema.json`, dans ce dossier.

Un fichier décrit **un** circuit : une ligne centrale déjà exprimée en mètres de jeu
(l'échelle est appliquée par l'éditeur), avec la largeur, la surface et les ouvrages
de chaque point, plus les règles de course (checkpoints, portes, tours). Les jeux ne
contiennent aucun code géographique : ils ne lisent ni `origin`, ni `waypoints`.

## Exemple

```jsonc
{
  "format": "cambotrack",
  "version": 1,
  "id": "angkor-petit-circuit",
  "hash": "9f2c…64 caractères hexadécimaux",
  "name": "Petit Circuit perso",
  "author": "",
  "created": "2026-11-26T14:00:00Z",
  "games": ["3d_buggy", "cambodia_rally"],
  "kind": "loop",
  "laps": 3,
  "scale": 2.5,
  "vertical_scale": 2.5,
  "road_width": 11.0,
  "spacing": 4.0,
  "origin": { "lat": 13.41, "lon": 103.86, "ele": 18.0 },
  "length_real_m": 17750,
  "length_game_m": 7100,
  "elevation": { "source": "copernicus-glo90/open-meteo", "min": 12, "max": 31, "climb_m": 40 },
  "surfaces": ["asphalt", "concrete", "paved", "gravel", "dirt", "sand", "unknown"],
  "points": [[0.0, 0.0, 0.0, 11.0, 0, 0], [0.12, 0.0, -4.0, 11.0, 0, 0]],
  "checkpoints": [180, 410, 655],
  "gates": [120, 300],
  "waypoints": [[13.41, 103.86]],
  "allowed_classes": ["primary", "secondary", "tertiary", "unclassified", "residential", "track"],
  "attribution": "© OpenStreetMap contributors (ODbL 1.0) ; relief : Copernicus DEM GLO-90 via Open-Meteo"
}
```

## Champs

| Champ | Type | Obligatoire | Rôle |
|---|---|---|---|
| `format` | `"cambotrack"` | oui | Identifie le fichier. |
| `version` | entier | oui | Version majeure du format : `1`. Un jeu refuse toute valeur supérieure à celle qu'il connaît. |
| `id` | chaîne `[a-z0-9-]`, 1 à 64 caractères, sans tiret au début ni à la fin | oui | Identifiant stable : nom du fichier (`<id>.cambotrack.json`) et clé du catalogue. |
| `hash` | 64 caractères hexadécimaux minuscules | oui | SHA-256 de la forme canonique (voir plus bas). Identité du circuit en multijoueur, clé du cache. |
| `name` | chaîne, 1 à 80 caractères | oui | Nom affiché. |
| `author` | chaîne, 0 à 60 caractères | non | Auteur affiché. |
| `created` | date ISO 8601 UTC | non | Date de création ou de dernière publication. |
| `games` | tableau de `"3d_buggy"` / `"cambodia_rally"` | non | Jeux visés. Absent ou vide : les deux. |
| `kind` | `"loop"` ou `"stage"` | oui | Boucle fermée, ou spéciale d'un point A à un point B. |
| `laps` | entier de 1 à 20 | boucle seulement | Nombre de tours. Absent : 1. Une spéciale n'en a pas, ou `1` : les jeux refusent toute autre valeur sur une spéciale. |
| `scale` | nombre de 1 à 10, 3 décimales au plus | oui | Mètres réels par mètre de jeu, à l'horizontale. |
| `vertical_scale` | nombre de 0,5 à 50, 3 décimales au plus | oui | Mètres réels par mètre de jeu, à la verticale. Égal à `scale`, il conserve les pentes réelles. |
| `road_width` | nombre de 3 à 30, 2 décimales au plus | oui | Largeur de base, en mètres de jeu. |
| `spacing` | nombre de 1 à 20, 2 décimales au plus | oui | Distance visée entre deux points, en mètres de jeu. |
| `origin` | `{lat, lon, ele}` | non | Point de départ sur la Terre (WGS84, altitude en mètres) : il vaut `(0, 0, 0)` dans le jeu. Sert à rouvrir le circuit dans l'éditeur. |
| `length_real_m`, `length_game_m` | nombres | non | Longueur d'un tour (boucle) ou de la spéciale. Informatif. |
| `elevation` | `{source, min, max, climb_m}` ou `null` | non | Origine du relief, altitudes réelles extrêmes, dénivelé positif réel. `null` : circuit plat. |
| `surfaces` | tableau de 1 à 32 noms | oui | Table des surfaces ; les points y renvoient par indice. |
| `points` | tableau de 8 à 20 000 points | oui | La ligne centrale. Voir plus bas. |
| `checkpoints` | tableau d'indices de points | oui (peut être vide) | Checkpoints, dans l'ordre de la course. |
| `gates` | tableau d'indices de points | non | Portes bonus. Absent : le jeu en place lui-même. Vide : aucune. Les deux cas n'ont pas le même hash. |
| `jumps` | tableau d'indices de points | non | Tremplins posés à la main. Absent : le jeu place les siens (comme avant ce champ). Vide : aucun. Présent, il entre dans le hash. |
| `roundabouts` | tableau de 0 à 50 `[x, z, r, w]` | non | Ronds-points en anneau : on peut tourner autour de leur île dans les deux sens. Voir « Ronds-points ». Présent, il entre dans le hash. |
| `waypoints` | tableau de `[lat, lon]` | non | Clics de l'éditeur, pour reprendre l'édition. |
| `allowed_classes` | tableau de classes `highway` | non | Classes de routes autorisées au routage dans l'éditeur. |
| `attribution` | chaîne, 0 à 300 caractères | non | Mention des sources, affichée par les jeux à l'écran de chargement. |
| `scenery` | objet | non | Le décor du lieu réel, lu par l'éditeur (bâtiments, eau, couverture du sol). Voir « Décor ». Hors du hash. |
| `objects` | objet | non | Les objets posés à la main sur la carte, pris dans la bibliothèque des objets du jeu. Voir « Objets posés ». Hors du hash. |
| `stretches` | objet `{v, items}` | non | Le genre de lieu de chaque tronçon du parcours (front de mer, marché…), pour son décor. Voir « Tronçons ». Hors du hash. |
| `photos` | tableau de 0 à 24 photos | non | Photos des lieux du parcours, pour qui habille le circuit (pas pour être affichées). Voir plus bas. Hors du hash. |

Un champ inconnu est **ignoré** par les jeux (compatibilité ascendante). L'éditeur
conserve les champs qu'il connaît seulement. Il ajoute un champ `editor` (ses
réglages : lissage, pistes rétrécies, largeur des ponts, espacement des
checkpoints, portes automatiques, lissage du relief, distance admise pour les photos,
monuments connus retirés par l'auteur, `roundabouts: false` quand les ronds-points
sont laissés comme la route, `stretch_marks` : les limites des tronçons, `[lat, lon, genre]`) pour les retrouver à la réouverture : les jeux
ne le lisent pas et il n'entre pas dans le hash.

## Géométrie

- **Axes** : `x` vers l'est, `y` vers le haut, `z` vers le sud. Le nord est `−z`,
  l'avant de Godot. Unités : mètres de jeu, arrondis au centimètre (2 décimales
  au plus, largeur comprise).
- **Point** : `[x, y, z, largeur, indice_surface, drapeaux]`.
  - `largeur` : largeur de la route à ce point, en mètres de jeu (3 à 30).
  - `indice_surface` : indice dans `surfaces`.
  - `drapeaux` : champ de bits. bit 0 (`1`) = pont, bit 1 (`2`) = tunnel. Les
    autres bits sont réservés et ignorés.
- Les points sont **dans le sens de la course**. Le départ est toujours le point 0,
  qui vaut `[0, 0, 0, …]`.
- **Boucle** : fermée implicitement, le premier point n'est pas répété. Le segment
  de fermeture (dernier point → point 0) est un segment comme les autres : il
  suit la règle d'écart ci-dessous, et l'éditeur lui donne le même pas qu'aux
  autres (la boucle est découpée en pas égaux le long de la courbe). L'arrivée
  est la ligne de départ.
- **Spéciale** : l'arrivée est le dernier point.
- **Orientation** (lacet) pour une direction `(dx, dz)` : `atan2(-dx, -dz)`.
- **Écart entre deux points consécutifs** (à l'horizontale, fermeture comprise) :
  de 0,5 à 50 m de jeu. La **pente** entre deux points consécutifs ne dépasse pas
  60 % (`|dy| ≤ 0,6 × distance horizontale`).
- **Longueur** d'un tour ou de la spéciale : au moins 400 m de jeu.

## Surfaces

Noms reconnus par les jeux :

| Nom | Dans le jeu |
|---|---|
| `asphalt`, `concrete`, `paved` | route revêtue (asphalte) |
| `gravel` | gravier |
| `dirt`, `unknown` | piste de terre |
| `sand` | sable |
| `mud` | boue |

Un nom que le jeu ne connaît pas est traité comme `dirt`.

## Checkpoints, portes et tremplins

- `checkpoints` : indices de points **strictement croissants**. Le départ et
  l'arrivée en sont exclus : de `1` à `n − 1` pour une boucle, de `1` à `n − 2`
  pour une spéciale (`n` = nombre de points). Dans une course à plusieurs tours,
  ils valent pour chaque tour, et la ligne de départ compte comme un checkpoint
  de plus entre deux tours.
- `gates` : mêmes règles. Ce sont les portes bonus de Cambodia Rally (elles
  donnent des points sans changer le classement) ; l'éditeur les place sur les
  lignes droites.
- `jumps` : mêmes règles. Un tremplin de 1,3 m de haut et 8 m de long au point
  donné (celui que le jeu pose lui-même) ; le jeu tient les drapeaux et les bonus de
  temps à l'écart de son élan (40 m avant, 30 m après). Champ absent : le jeu place
  ses tremplins comme il l'a toujours fait ; présent, même vide, il ne place que ceux
  du fichier. L'éditeur n'écrit le champ que si l'auteur a choisi « Posés à la main »
  ou « Aucun » : un circuit fait sans ce choix reste le fichier qu'il était.
- Au plus 200 checkpoints, 400 portes et 100 tremplins.

## Ronds-points

`roundabouts` : un rond-point par élément, `[x, z, r, w]` en mètres de jeu, 2 décimales
au plus : le centre de l'île (dans le repère des points), son rayon `r` (1,5 à 40) et la
largeur `w` de l'anneau (3 à 30). Au plus 50.

- Le jeu pose une île ronde : une pelouse bordée d'une bordure jaune et noire de
  0,3 m, solide (une capsule de rayon `r`). Tout autour, de `r` à `r + w`, un anneau
  d'asphalte complet, à plat, au niveau du parcours à cet endroit. Le dévers du parcours
  s'annule en arrivant sur l'anneau. Rien n'est posé sur l'anneau, ni décor ni panneau.
- Le parcours fait le tour de l'île dans le sens de la circulation (antihoraire vu
  d'en haut, on roule à droite au Cambodge), sur le milieu de l'anneau. On peut aussi
  la contourner par l'autre côté : dans l'anneau, pas de « SENS INTERDIT », pas de
  remise en piste, et la progression reprend à la sortie. Un tour complet de l'île
  (plus que le parcours n'en fait) rapporte un petit bonus, une fois par passage.
- Un monument posé au centre (voir « Monuments ») y reste : l'anneau ne l'écarte pas.
- Champ absent : aucun rond-point, le circuit est construit et se conduit comme
  avant ce champ. L'éditeur l'écrit quand le tracé emprunte une voie
  `junction=roundabout` ou `circular` d'OpenStreetMap ; une île est à la taille du
  vrai rond-point (à l'échelle), et au moins à celle du monument qui s'y trouve.

## Tronçons

`stretches` est facultatif et **hors du hash** : `{"v": 1, "items": [[premier point,
dernier point, genre], ...]}`, 400 éléments au plus. Il dit quel genre de lieu chaque
tronçon du parcours traverse ; le jeu y met le décor de ce genre au lieu de sa campagne
(rizières, maisons sur pilotis, buffles), et la couverture du sol près de la route suit.

| Genre | Ce que le jeu y met |
|-------|---------------------|
| `seafront` | front de mer : digue à blocs en chevrons côté eau, filaos, paillotes, mur de moellons côté terre, lampadaires |
| `market` | marché : étals et parasols au bord de la route, voitures et motos garées, tuk-tuks |
| `boulevard` | boulevard : lampadaires à bannières, panneaux doubles sans marque, palmiers, haies |
| `hill` | colline boisée : forêt jusqu'au bas-côté, mur de moellons, lampadaires ; les macaques restent |
| `bungalows` | rangées de bungalows à toit rouge derrière un grillage, filaos |
| `beach` | plage : palmiers côté eau, parasols et transats, étals côté terre |

- Les indices sont ceux de `points`. Sur une boucle, un tronçon peut passer le départ
  (dernier point avant le premier). Sur une spéciale, non.
- Un élément mal formé, d'un genre inconnu ou dont les deux points sont le même est
  ignoré. Champ absent, d'une autre version ou vide : le circuit est construit comme
  avant ce champ.
- L'éditeur l'écrit à partir des limites que l'auteur pose sur le tracé (`editor.stretch_marks`) :
  chaque tronçon va de sa limite à la suivante, le dernier d'une boucle jusqu'à la
  première ; une limite « Campagne du jeu » termine un tronçon sans en commencer un.
  Le fichier ne dit pas où les photos qui ont servi à choisir ont été prises.

## Photos

`photos` est facultatif. Les photos **ne sont pas faites pour être affichées** : elles
décrivent les lieux du parcours à qui habille le circuit (décor, bâtiments, végétation),
en petite taille pour être lues vite. Chaque photo a été prise à moins d'une distance
choisie dans l'éditeur (100 m réels par défaut) du parcours ; elle est rangée à sa
place, dans le repère des points. Les photos **n'entrent pas dans le hash** : deux
fichiers de même hash ont la même route, pas forcément les mêmes photos. Un jeu
qui ne connaît pas ce champ l'ignore, comme tout champ inconnu.

Les photos prises au même endroit forment un **lieu** (`spot`, numéroté de 1 le long
du parcours). Dans un lieu, chaque photo a un **rôle** (`view`) : `front` la route
qui vient, `left` et `right` ses deux côtés pour qui roule dans le sens du circuit,
`extra` ce qui décrit davantage l'endroit, `monument` un monument qui se dresse là
(voir « Monuments »). Par défaut l'éditeur les donne dans l'ordre de prise de vue
(devant, gauche, droite, puis en plus) ; on peut les changer, et seul l'auteur dit
qu'une photo montre un monument. Le tableau est rangé lieu par lieu, dans l'ordre
`front`, `left`, `right`, `extra`, `monument`.

```json
{"name":"20261125_172646.jpg","spot":1,"view":"front","lat":13.416314,"lon":103.853748,"ele":23.4,
 "taken":"2026-11-25T17:26:46","bearing":214.5,
 "point":57,"at_m":228.3,"side":"left","offset_m":8.02,"x":-13.75,"z":-221.9,
 "w":320,"h":240,"image":"data:image/jpeg;base64,/9j/4AAQ…"}
```

| Champ | Type | Obligatoire | Rôle |
|---|---|---|---|
| `name` | chaîne, 1 à 120 caractères | oui | Nom du fichier d'origine. Informatif. |
| `spot` | entier de 1 à 24 | non | Le lieu : les photos prises à moins de 30 m réels de la première photo d'un lieu en sont. Numéroté le long du parcours. Absent des fichiers écrits avant le 27 novembre 2026 au soir. |
| `view` | `"front"`, `"left"`, `"right"`, `"extra"` ou `"monument"` | non | Ce que montre la photo à ce lieu (voir plus haut). Absent comme `spot`. |
| `lat`, `lon` | nombres, 6 décimales au plus | oui | Où la photo a été prise (WGS84), lu dans ses métadonnées. |
| `ele` | nombre, en mètres | non | Altitude lue dans les métadonnées. |
| `taken` | `AAAA-MM-JJTHH:MM:SS` | non | Date de prise de vue, à l'heure de l'appareil (sans fuseau). |
| `bearing` | nombre de 0 à 360 exclu | non | Direction dans laquelle l'appareil regardait, en degrés depuis le nord. |
| `point` | indice de point | oui | Le point du parcours le plus proche de la photo. |
| `at_m` | nombre | oui | Distance de ce point depuis le départ, en mètres de jeu. Informatif. |
| `side` | `"left"` ou `"right"` | oui | Côté de la route où la photo a été prise, pour qui roule dans le sens du parcours. |
| `offset_m` | nombre, 2 décimales au plus | oui | Distance de la photo à ce point, en mètres de jeu. |
| `x`, `z` | nombres, 2 décimales au plus | oui | La place de la photo dans le repère des points (`+x` est, `+z` sud), en mètres de jeu. |
| `w`, `h` | entiers de 1 à 4096 | oui | Taille de l'image en pixels. |
| `media` | 16 chiffres hexadécimaux | non | L'élément de la médiathèque de l'auteur (`phlov-footage/geomedia`, partagée avec l'éditeur de phlov) d'où vient la photo. |
| `publish` | `true` | non | L'auteur a coché « publiable » : la photo peut partir avec le circuit envoyé au catalogue public. Absent : elle n'y part pas. |
| `image` | URI `data:image/jpeg;base64,…` de 400 000 caractères au plus | oui | L'image, réduite par l'éditeur (320 pixels au plus grand côté, 512 avant le 27 novembre 2026 au soir) et réencodée : elle ne porte plus aucune métadonnée. |

Le catalogue est public : un circuit **envoyé** n'y emporte que ses photos marquées
`"publish": true` (les autres, leur image comme leur position, restent dans le fichier
téléchargé et sur l'ordinateur de l'auteur). Les photos étant hors du hash, le fichier
envoyé a le même hash.

Qui lit le fichier écarte une photo qu'il ne peut pas utiliser (image qui n'est
pas un JPEG en `data:`, indice hors du parcours, `spot` ou `view` qui n'en est pas
un…) sans refuser le circuit.

`tools/circuit-editor/photos-brief.mjs` sort les photos d'un fichier en images
séparées avec une fiche par lieu (`brief.md`), pour qui habille le circuit.

## Décor

`scenery` est facultatif. L'éditeur l'écrit à partir des données d'**Overture Maps**
(bâtiments d'OpenStreetMap et de Microsoft, eau et usage du sol d'OpenStreetMap,
couverture du sol d'ESA WorldCover) lues autour du parcours, sans autre aide : c'est
le décor du lieu réel. Un jeu qui le connaît construit ce décor au lieu du sien ; un jeu
qui ne le connaît pas l'ignore. Le décor **n'entre pas dans le hash** : deux fichiers de
même hash ont la même route, pas forcément le même décor (un jeu qui garde un circuit
par son hash le remplace quand `scenery.made` diffère).

```json
"scenery": {"v": 1, "made": "2026-11-27T20:40:00Z",
  "source": "Overture Maps 2026-11-18.0 : OpenStreetMap (ODbL), Microsoft ML Buildings (ODbL), ESA WorldCover 2021 (CC BY 4.0)",
  "cover": {"cell": 16, "x0": -480, "z0": -400, "w": 64, "h": 58, "rle": "12u3c.4f…"},
  "buildings": [[12.4, -30.1, 14.2, 7.5, 104, 6, 1], …],
  "water": [{"kind": "pond", "ring": [[30.5, -80.2], [41.0, -79.8], …]}, …],
  "roads": [[1, 4, 0, 52.3, -61.0, 80.1, -75.42, 131.0, -80.5], …]}
```

| Champ | Type | Rôle |
|---|---|---|
| `v` | `1` | Version du décor. Un jeu ignore un décor d'une version qu'il ne connaît pas. |
| `made` | date ISO 8601 UTC | Quand le décor a été lu. |
| `source` | chaîne | Les sources et leurs licences, à afficher avec l'`attribution`. |
| `cover` | objet | La couverture du sol sur une grille alignée sur les axes, en mètres de jeu : `cell` le côté d'une case, `x0`, `z0` le coin (x et z les plus petits), `w` × `h` cases rangées par lignes de z croissant, x croissant dans une ligne. `rle` : la suite des classes, chaque lettre précédée de son nombre de répétitions quand il dépasse 1. Lettres : `u` ville ou village bâti, `c` cultures (rizières), `f` forêt, `g` herbe, `s` broussaille, `b` sol nu, `w` zone humide, `m` mangrove, `a` eau, `.` inconnu. Elle couvre le parcours avec 400 m réels de marge. |
| `buildings` | tableau | Les bâtiments à moins de 150 m réels du parcours et pas sur la route : `[x, z, longueur, largeur, angle, hauteur, sorte]`. `x`, `z` : le centre, en mètres de jeu (2 décimales). `longueur` ≥ `largeur` : le rectangle qui contient l'emprise, en **mètres réels** (1 décimale). `angle` : direction du grand côté, en degrés de 0 à 179, comptés de l'est vers le nord. `hauteur` : en mètres réels, 0 si inconnue. `sorte` : 0 inconnue, 1 habitation, 2 commerce, 3 bâtiment public, 4 culte, 5 école, 6 industrie ou entrepôt, 7 hôtel. Au plus 8 000, les plus proches du parcours d'abord. |
| `water` | tableau | Les plans d'eau surfaciques (étangs, lacs, rivières larges, bassins) qui touchent la zone de `cover` : `kind` (`pond`, `lake`, `river`, `reservoir`, `canal`, `water`), `ring` le contour extérieur fermé implicitement, en mètres de jeu (2 décimales), simplifié à 0,5 m de jeu près et coupé au cadre de `cover`. |
| `roads` | tableau, facultatif | Les rues et routes d'OpenStreetMap à moins de 150 m réels du parcours, **sauf celles qu'il emprunte** : `[classe, surface, pont, x0, z0, x1, z1, …]`, une ligne brisée d'au moins 2 points en mètres de jeu (2 décimales), simplifiée à 0,3 m de jeu près. `classe` : 0 grande route (`motorway`, `trunk`, `primary`, `secondary` et leurs bretelles), 1 rue (`tertiary` et sa bretelle, `unclassified`, `residential`, `living_street`, `road`), 2 desserte (`service`), 3 piste (`track`). `surface` : 0 `asphalt`, 1 `concrete`, 2 `paved`, 3 `gravel`, 4 `dirt`, 5 `sand`, 6 `unknown` (une surface inconnue en ville, case `u` de `cover`, est écrite `paved`). `pont` : 1 sur un pont, 0 au sol ; les tunnels ne sont pas écrits. Une rue qui rejoint ou croise le parcours va jusqu'à son axe : c'est le jeu qui la coupe au bord de sa route. Les chemins piétons, cyclables et sentiers (`footway`, `path`, `cycleway`…) ne sont pas des rues. Au plus 6 000 lignes et 200 000 nombres. |

Les positions sont dans le repère des points (`+x` est, `+z` sud, à l'échelle du
circuit). Les tailles des bâtiments restent en mètres réels : un jeu choisit ses propres
modèles et leur espacement à son échelle.

Les rues de `roads` restent dans le jeu comme dans la réalité, aucune n'est retirée,
mais le parcours reste le seul chemin : le jeu pose chaque rue sur le sol (revêtue ou
en terre selon `surface`, à la largeur de sa `classe` à l'échelle du jeu), garde ses
maisons, ses plantes et son décor hors de la chaussée, et ferme chaque débouché sur
le parcours par une rangée de barrières en travers, quelques mètres après le bord de
la route. Sans `roads`, le circuit est construit exactement comme avant.

## Objets posés

`objects` est facultatif. Ce sont les objets que l'auteur a choisis dans la
**bibliothèque des objets** (`objects-library.js`, à côté de l'éditeur : tous les objets
de décor de 3D Buggy, avec leur taille et une vignette, sortis du jeu par
`tools/object_library.gd`) et posés lui-même sur la carte. Le jeu les met **exactement
là**, au sol (ou sur la route, si l'auteur les y a mis), tournés comme indiqué, avec
leurs collisions ; la végétation et le décor du jeu leur laissent la place. Ils
**n'entrent pas dans le hash** (c'est de l'habillage, comme `scenery`) : un jeu qui garde
un circuit par son hash le remplace quand `objects.made` diffère. Relire le décor du
lieu réel (`scenery`) ne touche pas aux objets posés.

```json
"objects": {"v": 1, "made": "2026-11-28T01:10:00Z",
  "items": [["palm_a", 12.5, -30.25, 90, 1], ["gable_house_a", 40.1, 12.0, 180, 1.2,
    {"stretch": [1, 1.5, 1.2], "colors": [["#d6d6cf", "#2050c0"]]}]]}
```

| Champ | Type | Rôle |
|---|---|---|
| `v` | `1` | Version. Un jeu ignore des objets d'une version qu'il ne connaît pas. |
| `made` | date ISO 8601 UTC | La dernière modification des objets. |
| `items` | tableau de 0 à 2 000 objets | `[sorte, x, z, cap, taille]`, ou `[sorte, x, z, cap, taille, retouche]`. |

- `sorte` : l'identifiant de l'objet dans la bibliothèque, `[a-z0-9_]`, 1 à 48
  caractères. Un jeu qui ne connaît pas une sorte saute cet objet, sans refuser le
  circuit.
- `x`, `z` : la place de l'objet (l'origine du modèle, au sol), dans le repère des
  points (`+x` est, `+z` sud), en mètres de jeu, 2 décimales au plus, `|x|` et
  `|z|` ≤ 60 000.
- `cap` : la direction vers laquelle regarde la **face avant** de l'objet (l'axe `+z`
  du modèle), en degrés depuis le nord dans le sens des aiguilles d'une montre :
  `0` nord (`−z`), `90` est (`+x`), `180` sud, `270` ouest. De 0 à 360 exclu,
  1 décimale au plus. Dans Godot : `Basis(Vector3.UP, PI − deg_to_rad(cap))`.
- `taille` : facteur de taille, de 0,5 à 2, 2 décimales au plus (`1` : la taille du
  jeu).
- `retouche` (facultative, depuis le 3 décembre 2026) : l'objet retouché dans
  l'éditeur, pour lui seul. Un jeu qui ne la connaît pas l'ignore et construit
  l'objet tel qu'il est dans le jeu ; une retouche malformée est ignorée, jamais
  l'objet.
  - `stretch` : `[largeur, hauteur, profondeur]`, chacune de 0,5 à 2, 2 décimales au
    plus : l'objet étiré selon ses propres axes (`x`, `y`, `z` du modèle), en plus de
    `taille`. Son emprise et ses collisions s'étirent avec lui. Absent : `[1, 1, 1]`.
  - `colors` : 1 à 3 paires `["#de", "#vers"]` (`#rrggbb`, minuscules, comme on les
    voit : sRGB). `de` est l'une des couleurs principales de l'objet (`pal` de sa
    ligne dans la bibliothèque, celles qui couvrent le plus de sa surface). Le jeu
    repeint toute couleur du modèle qui est de la même peinture que `de` : à 20 près
    (sur 255, sur chaque canal), ou de la même teinte (les parts des trois canaux
    dans leur somme, à 0,05 près au total) avec une clarté (la somme des canaux, 60
    au moins) entre la moitié et le double de celle de `de`. Elle prend `vers` à sa
    propre clarté (`vers` × sa somme / la somme de `de`), si bien que les deux tons
    de tuile d'un toit restent deux tons de la nouvelle couleur. Quand deux `de`
    conviennent, le plus proche l'emporte. Une paire de couleurs égales ne s'écrit
    pas.
  - L'éditeur n'écrit pas de retouche qui ne change rien.

Qui lit le fichier écarte un objet malformé (sorte qui n'en est pas une, nombre
non fini ou hors des bornes) sans refuser le circuit.

La sorte `esplanade` (depuis le 17 décembre 2026, groupe « Sol » de la bibliothèque,
famille `"f": "g"`) n'est pas un modèle mais une **place pavée où l'on peut rouler** :
un rectangle de 24 m de côté fois `taille` et `stretch` (largeur selon `x` du modèle,
profondeur selon `z`), coins arrondis de 1,5 m, orienté par `cap`. Le jeu l'étend comme
la route du circuit, à la hauteur du circuit là où il passe le plus près ; s'il chevauche
la route du circuit, on y entre en voiture (devant une statue, un marché). On n'y a ni
« mauvais sens » ni remise en piste ; le décor, les maisons du lieu réel qui y mordent et
les rues qui y aboutissent en sont écartés. Les couleurs ne s'y retouchent pas (pas de
`pal`). Un fichier dont les `recipes` définissent une sorte `esplanade` garde la sienne.

## Objets faits de données

`recipes` est facultatif (depuis le 3 décembre 2026). Ce sont des **sortes d'objets
décrites par une recette** : une liste de formes simples (boîtes, cylindres et cônes,
sphères, toits à deux pans), chacune avec sa place, sa taille, sa couleur. Le jeu les
construit au chargement comme ses objets écrits en code, sans rien savoir d'elles à
l'avance : un nouveau monument, ou un objet du jeu refait, n'a besoin ni d'une nouvelle
version du jeu ni de son code. Une recette se pose comme tout autre objet, par une ligne
de `objects` dont la sorte est son identifiant ; elle se retouche de même. Le champ
**n'entre pas dans le hash**. Un jeu qui ne connaît pas `recipes` l'ignore et saute les
objets dont il ne connaît pas la sorte : il montre le circuit sans eux.

```json
"recipes": {"v": 1, "kinds": {
  "stupa_blanc": {"name": "Stupa blanc", "hit": "solid", "parts": [
    {"t": "box", "at": [0, 0, 0], "size": [4, 0.6, 4], "color": "#d8d4c8"},
    {"t": "cyl", "at": [0, 0.6, 0], "size": [3, 2, 3], "top": 0.6, "sides": 16, "color": "#f2efe6"},
    {"t": "sphere", "at": [0, 2.4, 0], "size": [1.8, 1.4, 1.8], "color": "#f2efe6"},
    {"t": "cyl", "at": [0, 3.6, 0], "size": [0.5, 2.2, 0.5], "top": 0, "color": "#d9a520", "m": "metal"},
    {"t": "roof", "at": [0, 0.6, 3], "size": [2, 0.8, 1.2], "rot": [0, 90, 0], "color": "#a03c28"}
  ]}
}}
```

| Champ | Type | Rôle |
|---|---|---|
| `v` | `1` | Version. Un jeu ignore des recettes d'une version qu'il ne connaît pas. |
| `kinds` | objet, 1 à 64 recettes | Identifiant de la sorte → sa recette. |

L'identifiant est une sorte comme celles de `objects` (`[a-z0-9_]`, 1 à 48 caractères).
S'il est aussi celui d'un objet du jeu, **la recette l'emporte dans ce fichier** :
c'est ainsi qu'un objet du jeu est refait sans toucher au jeu. L'éditeur n'écrit dans le
fichier que les recettes dont un objet posé se sert, et il change `objects.made` quand
l'une d'elles change (c'est par `objects.made` qu'un jeu sait que l'habillage a changé).

Une recette :

| Champ | Type | Rôle |
|---|---|---|
| `name` | texte, 1 à 60 caractères | Son nom dans l'éditeur. Le jeu ne le lit pas. |
| `hit` | `"solid"` (défaut), `"soft"` ou `"none"` | Ses collisions : un obstacle, un obstacle mou (il freine, comme la paille), ou rien. |
| `parts` | tableau de 1 à 200 pièces | Les formes, dans l'ordre où elles ont été posées. |
| `by`, `updated` | texte (40 au plus), date ISO 8601 UTC | Facultatifs : qui l'a faite, quand elle a changé (la bibliothèque partagée garde la plus récente). Le jeu ne les lit pas. |

Le repère d'une recette est celui des objets du jeu : l'origine **au sol, au centre de
l'emprise**, `+Y` vers le haut, `+Z` la face avant (celle que « Face à la route »
tourne vers la route), `+X` à droite de qui regarde cette face. Les longueurs sont en
mètres du jeu, à la taille 1.

Une pièce :

| Champ | Type | Rôle |
|---|---|---|
| `t` | `"box"`, `"cyl"`, `"sphere"` ou `"roof"` | La forme. Une forme inconnue est sautée, pas la recette. |
| `at` | `[x, y, z]`, 2 décimales au plus | Le **centre de sa base** (le milieu de sa face du dessous, avant de la tourner) : `x` et `z` de −40 à 40, `y` de −5 à 60. |
| `size` | `[largeur, hauteur, profondeur]`, chacune de 0,02 à 60, 2 décimales au plus | Sa taille selon `X`, `Y`, `Z`, avant de la tourner. |
| `rot` | `[rx, ry, rz]` en degrés, chacun de −180 à 180, 1 décimale au plus ; facultatif (`[0, 0, 0]`) | La pièce tournée **autour du centre de sa base** : d'abord `rz` autour de `Z`, puis `rx` autour de `X`, puis `ry` autour de `Y` (`R = Ry · Rx · Rz`, la règle de la main droite : un `ry` positif tourne `+X` vers `−Z`). Dans Godot : `Basis.from_euler(Vector3(rx, ry, rz))` en radians (ordre YXZ). |
| `color` | `"#rrggbb"`, minuscules | Sa couleur, comme on la voit (sRGB). |
| `m` | `"matte"` (défaut), `"paint"`, `"metal"`, `"glass"` ou `"glow"` | Sa matière : mate, peinte (brillante), métal, verre, lumineuse (une lampe). Une matière inconnue est mate. |
| `top` | nombre de 0 à 2, 2 décimales au plus ; `cyl` seulement (défaut `1`) | La section du haut, en part de celle de la base : `0` un cône ou une pyramide, `1` un cylindre, entre les deux un tronc de cône. |
| `sides` | entier ; `cyl` de 3 à 24, `sphere` de 6 à 16 (défaut `12`) | Le nombre de faces autour. |

Les formes, dans le repère de la pièce (sa base centrée sur l'origine, dans le plan
`y = 0`) :

- `box` : la boîte de `−l/2` à `l/2` en `X`, de `0` à `h` en `Y`, de `−p/2` à `p/2` en `Z`.
- `cyl` : un prisme à `sides` faces de `y = 0` à `y = h`. Sa section est le polygone
  régulier **circonscrit** au cercle de rayon 1 (ses faces le touchent ; ses sommets
  sont aux angles `(2k + 1)·π/sides`, à `1/cos(π/sides)` du centre, l'angle compté de
  `+X` vers `+Z`), étiré de `l/2` en `X` et de `p/2` en `Z` : avec 4 faces, c'est
  exactement le rectangle `l × p` ; avec 12, un cylindre de diamètre `l`. La section
  du haut est celle de la base multipliée par `top`. Les deux bouts sont fermés.
- `sphere` : l'ellipsoïde inscrit dans la boîte ci-dessus (centre à `y = h/2`), à
  `sides` fuseaux et `max(4, arrondi(2 × sides / 3))` tranches.
- `roof` : un toit à deux pans, le faîte le long de `X` : la base est le rectangle
  `l × p` à `y = 0`, le faîte va de `(−l/2, h, 0)` à `(l/2, h, 0)` ; deux pans, deux
  pignons triangulaires, le dessous fermé.

**Coût** d'une pièce : `box` 12, `roof` 8, `cyl` 4 × `sides`, `sphere` 2 × `sides` ×
tranches. Une recette coûte au plus **3 000** ; l'éditeur refuse d'en ajouter au-delà.
Un jeu ne lit que les 200 premières pièces de la liste (une pièce mal formée y tient sa
place, sans être construite) et s'arrête à la première pièce valable qui ferait dépasser
le coût : rien de ce qui la suit n'est lu.

**Collisions** (`hit` autre que `"none"`) : une pièce est un obstacle quand son point
le plus bas est à moins de 1,6 m du sol, que son sommet dépasse 0,25 m, et que son
emprise au sol fait au moins 0,3 m dans sa plus grande dimension. L'emprise d'une
pièce qui n'est tournée qu'autour de `Y` (`rx = rz = 0`) est son rectangle `l × p`
tourné ; celle d'une pièce penchée, le rectangle droit qui contient les huit coins de
sa boîte tournée. L'obstacle est une capsule couchée le long du grand côté de ce
rectangle, large comme son petit côté, du sol jusqu'au sommet de la pièce (un obstacle
n'a pas de dessous : une pièce qui commence à 1,5 m arrête aussi au ras du sol). Au plus
16 obstacles par recette : les pièces de plus grande emprise d'abord (à égalité, dans
l'ordre de la liste). Sous une pièce haute (un toit sur des poteaux), on passe.

**Couleurs** : un jeu garde les couleurs de ses modèles en linéaire sur 8 bits par canal ;
une couleur sombre y bouge d'un ton ou deux (`#a03c28` devient `#a03d26`). Les couleurs
principales d'un objet, celles qu'une retouche nomme dans `colors`, sont dites sur ces
couleurs-là ; la retouche reconnaît de toute façon une couleur à sa peinture, pas au ton
près.

L'emprise et la hauteur de l'objet entier sont celles de ses pièces ; `taille`, la
retouche (`stretch`, `colors`) et le cap d'une ligne de `objects` s'y appliquent comme à
tout objet. De loin, le jeu peut alléger le modèle (moins de faces, les plus petites
pièces omises) : cela ne se règle pas dans le fichier.

Qui lit le fichier écarte une pièce malformée (nombre non fini ou hors des bornes,
couleur qui n'en est pas une) sans refuser la recette, et une recette sans aucune pièce
valable sans refuser le circuit : les objets posés de cette sorte sont alors sautés.

### La bibliothèque partagée des recettes

Les recettes sont rangées dans le dépôt du site, dans **`tracks/objects.json`** :
`{"v": 1, "updated": "<date>", "kinds": {"<identifiant>": <recette>, ...}}`, les mêmes
recettes que dans un fichier, chacune avec son `by` et son `updated`. L'éditeur le lit
à l'ouverture (`https://stefan-cambodia.github.io/tracks/objects.json`), y ajoute les
recettes gardées sur l'ordinateur, et y envoie une recette avec le même jeton que pour
envoyer un circuit. Les jeux ne lisent pas ce fichier : un circuit porte ses recettes.

## Monuments

Les monuments ne sont pas un champ du fichier : ce sont des **objets posés** que
l'éditeur met lui-même. Il connaît :

- les monuments **modélisés**, dans `landmarks.js` à côté de l'éditeur
  (`window.CIRCUIT_LANDMARKS = {v: 1, items: [...]}`), un par ligne : `id` (fixe pour
  toujours), `kind` (l'objet de la bibliothèque qui est son modèle, ou une recette de
  la bibliothèque partagée `tracks/objects.json` : le circuit la porte alors dans
  `recipes`, comme pour tout objet fait de données), `lat`, `lon`
  (où il se dresse), `heading` (où regarde sa face avant, en degrés depuis le nord ;
  `null` : vers la route), `size`, `photo` (la photo d'où il vient), `osm` (son
  élément OpenStreetMap, quand il y en a un) ; s'y ajoutent, sur l'ordinateur de
  l'auteur seulement, ceux qu'il a pris d'un paquet de Chantrea 3D Factory et qui ne
  sont pas encore dans ce fichier (README, « Arrivés de la Factory ») ;
- les monuments **à modéliser** : chaque photo dont l'auteur a dit `"view":
  "monument"`. L'éditeur pose à sa place l'objet `monument_pending` (« Monument
  (modèle à venir) » : un socle et une statue bâchée), que l'auteur déplace là où
  le monument se dresse ; il s'en souvient sur cet ordinateur pour tout autre
  circuit qui passe là. Sa photo dit à qui le modélise à quoi il ressemble
  (`photos-brief.mjs` les range à part).

Quand un parcours passe à moins de 150 m réels d'un monument connu, l'éditeur le
pose parmi les objets (`objects`) s'il n'y est pas déjà (un objet de sa sorte à
moins de 60 m réels, le plus proche, chaque objet pour un seul monument) ; un
`monument_pending` à moins de 40 m d'un monument modélisé depuis est remplacé par
son modèle. Un monument modélisé que la chaussée du jeu recouvrirait (le monde du
jeu est `scale` fois plus petit que le vrai, sa route plus large) est écrit à la
place libre la plus proche, à 1,5 m de jeu au moins du bord de la route et à 45 m
réels au plus de sa place : c'est cette place que porte `objects`, celle du
monument ne change pas. Un monument que l'auteur retire d'un circuit
y reste retiré : son `id` est dans `editor.monuments_off` (photo marquée :
`photo:<id de la photo>`). Les jeux ne lisent que `objects` : un jeu qui ne connaît
pas encore un modèle saute l'objet, comme toute sorte inconnue.

## Hash

`hash` est le SHA-256 (hexadécimal, minuscules) du texte canonique ci-dessous,
encodé en UTF-8. Il couvre la géométrie et les règles, pas l'habillage (`id`, `name`,
`author`, `created`, `games`, `origin`, longueurs, `elevation`, `waypoints`,
`allowed_classes`, `attribution`). Deux fichiers de même hash donnent le même
circuit sur tous les téléphones.

Chaque ligne se termine par `\n` (y compris la dernière) :

```
cambotrack/1
kind=<kind>
laps=<laps, ou 1>
scale=<q3(scale)>
vertical_scale=<q3(vertical_scale)>
road_width=<q2(road_width)>
spacing=<q2(spacing)>
surfaces=<noms séparés par des virgules>
points=<nombre de points>
<x>,<y>,<z>,<largeur>,<indice_surface>,<drapeaux>;…   (un bloc par point, séparés par « ; », sans « ; » final)
checkpoints=<indices séparés par des virgules>
gates=<indices séparés par des virgules ; rien si la liste est vide ; « auto » si le champ est absent>
jumps=<indices séparés par des virgules ; rien si la liste est vide>      (seulement si le champ jumps est présent)
roundabouts=<x>,<z>,<r>,<w>;…   (q2 de chaque valeur, un bloc par rond-point, seulement si le champ roundabouts est présent)
```

- `q2(v) = floor(v × 100 + 0,5)` : un entier, en centimètres. `x`, `y`, `z` et
  `largeur` sont écrits avec `q2`.
- `q3(v) = floor(v × 1000 + 0,5)`.
- Les entiers sont écrits en décimal, sans zéro inutile ; zéro s'écrit `0`
  (jamais `-0`).
- `indice_surface` et `drapeaux` sont écrits tels quels.
- `gates=auto` (champ absent : le jeu place ses portes) et `gates=` (liste vide :
  aucune porte) sont deux circuits différents, de hash différent.
- La ligne `jumps=` n'existe que si le fichier a le champ `jumps` : un fichier sans
  ce champ garde le hash qu'il avait avant que le champ existe. Un jeu qui ne connaît
  pas le champ refuse un fichier qui l'a (son hash ne correspond plus) ; 3D Buggy le
  connaît, la branche `feature/custom-tracks` de Cambodia Rally pas encore.
- La ligne `roundabouts=` de même : seulement si le fichier a le champ.
- Les nombres du fichier ont au plus autant de décimales que leur quantification
  en garde (2 pour `q2`, 3 pour `q3`) : aucun n'est alors à la limite entre deux
  entiers, et le hash ne dépend pas de la bibliothèque qui lit le JSON.

Un jeu recalcule le hash à la lecture et refuse un fichier dont le hash ne
correspond pas.

## Limites vérifiées par les jeux

Une donnée venue du réseau n'est jamais fiable. Avant toute construction :

- fichier de 4 Mio au plus (4 194 304 octets), JSON valide, objet à la racine ;
- `version` : entier ; supérieur à 1, refus avec un message clair ;
- 8 à 20 000 points ; chaque point est un tableau d'au moins 6 nombres finis ;
- `|x|` et `|z|` ≤ 60 000 ; `|y|` ≤ 3 000 ; largeur de 3 à 30 ;
- indices de surface dans la table ; drapeaux entiers de 0 à 255 ;
- checkpoints, portes et tremplins strictement croissants et dans les bornes ;
- ronds-points : 50 au plus, chacun d'au moins 4 nombres, centre dans les bornes de
  `x` et `z`, île de 1,5 à 40, anneau de 3 à 30 ;
- écarts, pentes et longueur minimale de la section Géométrie ;
- `laps × longueur` ≤ 300 km de jeu ;
- hash exact.

## Catalogue `tracks/index.json`

```json
{"format": "cambotrack-catalog", "version": 1, "updated": "2026-11-26T14:00:00Z", "tracks": [
  {"id": "angkor-petit-circuit", "name": "Petit Circuit perso", "file": "angkor-petit-circuit.cambotrack.json",
   "hash": "9f2c…", "kind": "loop", "laps": 3, "length_game_m": 7100, "climb_m": 40,
   "games": ["3d_buggy", "cambodia_rally"], "author": "", "updated": "2026-11-26T14:00:00Z",
   "bbox": [13.40, 103.83, 13.47, 103.90]}]}
```

- `file` est relatif au dossier `tracks/`. Les jeux n'acceptent qu'un nom de la
  forme `<id>.cambotrack.json`.
- `bbox` : `[sud, ouest, nord, est]` en degrés.
- `climb_m` : dénivelé positif réel d'un tour, `0` pour un circuit plat.
- Les jeux lisent au plus 500 entrées et 1 Mio.

## Où les jeux lisent le catalogue

Voir `README.md` (section Publication) : l'URL choisie, les délais mesurés et
l'URL de secours.
