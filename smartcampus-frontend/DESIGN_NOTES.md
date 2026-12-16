# Notes de design et d'intégration (assistant)

- **Liaison assistant** : le contrat `/visitor/sessions`, `/chat`, `/messages` était déjà respecté. Changements : délai client configurable (`VITE_CHAT_TIMEOUT_MS`, 200 s par défaut, doit dépasser `LLM_TIMEOUT_SECONDS`), message écrit sur l'accueil envoyé à l'assistant (une seule fois), affichage d'un compteur de secondes pendant que le modèle répond, chaque ligne d'une réponse a son propre sens d'écriture (arabe et français dans la même bulle).
- **Identité** : bleu de Sidi Bou Saïd, jaune jasmin, arche comme seul motif (logo, avatar de l'assistant, hero). Titres : Bricolage Grotesque ; texte : IBM Plex Sans Arabic (arabe + latin dans la même famille). Polices installées via npm (aucun CDN).
- **Variable d'environnement** : voir `.env.example`.
- Vérifié : `npm test` (67 tests), `npm run build`, captures ordinateur et mobile.
