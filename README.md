# waiterm

Terminal augmenté par LLM local : un vrai shell PTY (bash/zsh/pwsh),
plus une fonctionnalité de recherche/génération basée sur un petit LLM tournant
**entièrement en local**.

## Architecture

```
                +---------------------+
                |   UI (Textual)      |
                +----------+----------+
                           |
              +------------+-------------+
              |                          |
     +--------v--------+       +---------v----------+
     | CommandParser    |       |   RagPipeline       |
     | (heuristique)     |       | (Pré-Search->Rank    |
     +--------+---------+       |  ->Generation)       |
              |                 +---+------------+-----+
              |                     |            |
     +--------v---------+   +-------v----+  +----v-----------+
     | AsyncPtyShell     |   | Wikipedia  |  | LlamaCppProvider|
     | (pexpect+asyncio) |   | + DuckDuckGo|  | (GGUF local)    |
     +-------------------+   +------------+  +-----------------+
                                   |
                            +------v-------+
                            | LocalReranker |
                            | (sentence-    |
                            |  transformers)|
                            +---------------+
```

Le pipeline `RagPipeline` reprend exactement la logique en 3 étapes de la démo
Cohere/Weaviate (Pré-Search, Rank, Generation), mais chaque étape est remplacée
par une brique locale :

| Étape        | Démo Cohere/Weaviate       | waiterm (local)                                  |
|--------------|-----------------------------|---------------------------------------------------|
| Pré-Search   | Weaviate (bm25/neartext)    | package `wikipedia` + fallback DuckDuckGo         |
| Rank         | Cohere Rerank API           | `sentence-transformers` + cosine similarity        |
| Generation   | Cohere Generate API         | `llama-cpp-python` + modèle GGUF téléchargé en local |

## Installation en une ligne (pour tes testeurs)


```bash
curl -fsSL https://raw.githubusercontent.com/Drichdev/waiterm/main/install.sh | bash
```

## Installation manuelle (dev)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -e .   # ou: pip install -e . --upgrade si tu avais déjà un venv avec d'anciennes versions
cp .env.example .env   # ajuster si besoin
```

> `llama-cpp-python` compile des extensions natives. Sur Linux, `pip install`
> suffit généralement (wheel précompilé selon la plateforme). Pour activer le
> GPU (CUDA/Metal), voir la doc officielle de `llama-cpp-python` et régler
> `WAITERM_LLM_N_GPU_LAYERS` dans `.env`.

## Lancer

### Mode terminal (TUI classique)

```bash
waiterm
# ou directement :
python -m waiterm.app
```

### Mode application desktop (fenêtre native, interface bulles de chat)

`waiterm-desktop` ouvre une vraie fenêtre native (via `pywebview`) chargeant
une petite interface HTML/CSS/JS locale (`src/waiterm/webui/`) : messages de
l'utilisateur en bulle à droite (`border-radius: 50px`), réponses du LLM et
sorties de commandes à gauche sans bulle. Aucun serveur HTTP externe requis,
`pywebview` charge directement le fichier `index.html`.

```bash
waiterm-desktop
# ou directement :
python -m waiterm.desktop
```

Le pont Python↔JS est `src/waiterm/webui/bridge.py::Api`, exposé à la page
via `js_api`. Le shell y est un `PersistentShell` (pipes, pas de PTY) qui
conserve le répertoire courant et les variables d'environnement entre les
commandes — adapté à un rendu "bulle de chat" (contrairement au mode terminal
ci-dessus, il ne peut pas afficher des programmes plein écran type `vim`/`htop`).

`pywebview` s'appuie sur le moteur webview natif de l'OS :
- **macOS** : WebKit, inclus nativement, rien à installer.
- **Windows** : Edge WebView2, généralement déjà présent (sinon [le runtime
  officiel Microsoft](https://developer.microsoft.com/microsoft-edge/webview2/)).
- **Linux** : nécessite GTK ou Qt selon le backend, ex. `pip install pywebview[gtk]`
  (+ `sudo apt install gir1.2-webkit2-4.1` sur Debian/Ubuntu) ou `pywebview[qt]`.


### Générer un exécutable autonome (double-clic, sans Python installé)

```bash
pip install pyinstaller
pyinstaller waiterm_desktop.spec
# -> dist/waiterm-desktop/
```

Voir les commentaires en tête de `waiterm_desktop.spec` pour l'icône macOS et
les limitations (modèles GGUF téléchargés à côté de l'exécutable, pas embarqués).

Au premier lancement, le modèle par défaut (`qwen2.5-0.5b-instruct`, ~400 Mo)
est téléchargé automatiquement dans `./models`. Voir `waiterm/llm/model_manager.py`
pour changer de modèle (`WAITERM_DEFAULT_MODEL` dans `.env`) — d'autres petits
modèles (TinyLlama 1.1B, Phi-3-mini) sont déjà référencés dans le catalogue.

## Usage dans le terminal

- `ls -la`, `cd ..`, `git status`, ... → exécutés tel quel dans le vrai shell (PTY)
- `? qui a inventé la presse à imprimer` → question envoyée au pipeline RAG local
- `gen fais un backup du dossier logs en tar.gz` → le LLM propose UNE commande
  shell, insérée dans la barre de saisie pour relecture/validation avant exécution
- `Ctrl+L` efface l'affichage, `Ctrl+C` envoie SIGINT au processus shell en cours,
  `Ctrl+Q` quitte

## Structure du code

```
src/waiterm/
  config.py            # pydantic-settings, toutes les options (WAITERM_*)
  logging_setup.py      # rich + logging vers fichier tournant
  app.py                 # App Textual (assemble tout)
  shell/pty_shell.py     # PTY réel via pexpect, piloté en asyncio
  parser/command_parser.py  # heuristique shell vs question vs génération
  llm/
    base.py               # interface LLMProvider (remplaçable)
    llama_cpp_provider.py # inférence locale via llama.cpp
    model_manager.py      # catalogue + téléchargement des modèles GGUF
  search/
    wikipedia_search.py   # étape Pré-Search (wikipedia)
    web_search.py          # fallback web (DuckDuckGo)
    rerank.py               # étape Rank (sentence-transformers)
    rag_pipeline.py         # orchestration des 3 étapes + génération de commande
```

## Pistes d'évolution

- Remplacer l'heuristique de `CommandParser` par une classification LLM légère
  si le taux d'erreur (question mal détectée comme commande) devient gênant.
- Ajouter un cache disque (`diskcache`) pour les résultats Wikipédia/rerank.
- Support Ollama comme second `LLMProvider` (utile si l'utilisateur a déjà
  Ollama installé, évite de dupliquer le stockage des modèles).
- Historique persistant des questions/réponses (SQLite) pour ré-affiner le rerank.
