# Filip a Verča filmy

Appka na výběr filmu pro dva: kvíz, swipe, shoda. Běží na GitHub Pages, sdílená data ve Firebase (Firestore), filmy z TMDB.

- Filmy (`films.json`) se stahují každý den automaticky (GitHub Action `update.yml`).
- Potřebné secrets v repozitáři: `TMDB_KEY` (TMDB API klíč) a `FIREBASE_CONFIG` (objekt firebaseConfig z Firebase konzole).
- Ruční aktualizace: Actions → Aktualizace filmů a nasazení → Run workflow.

Data o filmech a plakáty: TMDB (themoviedb.org). Tato appka používá TMDB API, ale TMDB ji neschválilo ani nepodporuje.
