# VideoRemixPool Email Marketing (macOS Intel i9 + IONOS)

Aplicación de escritorio para **MacBook Intel i9 (x86_64)** que limpia miles de correos, elimina repetidos, corrige errores de extensión/dominio, ordena alfabéticamente y envía campañas optimizadas para **Bandeja Principal** usando tu buzón **Mail Basic de IONOS** (`info@videoremixpool.com`).

## Cómo abrir o compilar en tu Mac

1. Descomprime esta carpeta en tu Mac.
2. Si aún no tienes Python 3 con Tkinter, instala el paquete oficial de macOS desde `https://www.python.org/downloads/macos/` (o con Homebrew: `brew install python python-tk`).
3. **Para abrir la app al instante:** haz doble clic en **`Iniciar_Mac.command`** (si macOS pide permiso la primera vez, haz clic derecho → **Abrir**).
4. **Para crear la app nativa `.app` con ícono de sobre:** haz doble clic en **`Crear_APP_Mac.command`**. Compilará **`dist/VideoRemixPool_Mailer.app`** para arquitectura Intel (`x86_64`), lista para mover a **Aplicaciones**.

> **Nota:** Cuando uses la versión `.app` compilada, tu configuración (`config.json`) y la cola de envíos (`campanas.db`) se guardan de forma segura en `~/Library/Application Support/VideoRemixPool_Mailer/`.
