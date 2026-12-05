// The monuments already modelled in the game and where they stand (FORMAT.md,
// « Monuments »). The editor places each one by itself, among a circuit's
// objects, when the course passes within 150 m of it. One line per monument:
//   id       stays the same for ever (a circuit's editor.monuments_off names it)
//   kind     the object of the game's library that is its model, or a recipe of
//            the shared library (tracks/objects.json) when it came from Chantrea 3D Factory
//   lat, lon where it stands; heading: where its front looks, in degrees from
//            north (null: towards the road); size: as for a placed object
//   photo    the author's photo it was modelled from; osm: its OpenStreetMap element
// Added when a monument marked on a photo gets its model (README, « Monuments »),
// or from the editor's « Ligne pour landmarks.js » for a monument taken from the Factory.
window.CIRCUIT_LANDMARKS = {
  v: 1,
  items: [
    { id: 'kampot-equestrian-statue', kind: 'kampot_equestrian_statue', lat: 10.599058, lon: 104.1838276, heading: 29, size: 1,
      photo: '20261201_093838.heic', osm: 'node/6612806308', added: '2026-12-01' }
  ]
};
