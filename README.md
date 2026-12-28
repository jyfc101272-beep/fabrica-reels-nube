# Fábrica Automática de Reels en la Nube — \$0 Para Siempre (Buffer Free API + GitHub Actions)

Tu sistema ya está **100 % operativo y automatizado 24/7**, incluso con tu Mac apagada y con **\$0/mes de suscripción**:

- **Motor en la nube:** [publicar_buffer_nube.py](fabrica/publicar_buffer_nube.py) ejecutado automáticamente por GitHub Actions cada hora (`:05`).
- **Hosting de video gratis:** GitHub Releases (`reels-media-v1`, HTTPS directo que Buffer descarga sin ocupar tu Mac).
- **Auto-relleno infinito sobre Buffer Free:** Buffer Free permite 10 posts en cola simultánea por canal; cada hora GitHub Actions revisa tus canales conectados (`@minuto90off` y `@ultimomensajeoff`) y **apenas sale un Reel y baja de 10 a 9, sube y programa automáticamente el siguiente pendiente** de `colas_nube/`.
- **Seguridad:** tu `BUFFER_API_KEY` vive encriptada en los **GitHub Secrets** de este repositorio (nunca en el código).

---

## Cuentas automatizadas actualmente

| Cuenta | Plataforma | Automatización | Estado |
| :--- | :--- | :--- | :--- |
| **`@minuto90off`** | Instagram Reels | Buffer Free API + GitHub Actions 24/7 | **10/10 Reels V5.5 programados** (`28 dic – 3 ene`) |
| **`@ultimomensajeoff`** | Instagram Reels | Buffer Free API + GitHub Actions 24/7 | **10/10 Reels V4.5 + V3.5 pulidos programados** (`28 dic – 2 ene`) |
| **`@giroinesperadoof`** | Instagram Reels | Metricool Free (20 posts/mes gratis) + 4 clásicos V1.5 pulidos listos en Releases | **Listos para enero** |
| **`@giro.inesperadono`** | TikTok | Buffer Free (10/10 posts intactos) | **Activo** |

---

## Cómo agregar nuevos Reels en el futuro (1 solo comando, cero clics en la web)

1. Genera los videos nuevos y agrégalos a `colas_locales/<cuenta>.json` (`minuto90off.json` o `ultimomensajeoff.json`).
2. Corre **1 comando** en tu Mac:
   ```zsh
   cd "/Users/jesusy./Desktop/fabrica de videos"
   python3 fabrica/subir_cola_nube.py --all
   ```
3. **Listo.** Puedes cerrar la Mac: GitHub Actions detectará los nuevos Reels en `colas_nube/` y los irá metiendo automáticamente a Buffer conforme se liberen espacios (para siempre, \$0/mes).
4. Si quieres forzar una revisión inmediata sin esperar al minuto `:05`:
   ```zsh
   gh workflow run publicar_reels_ig.yml --repo jyfc101272-beep/fabrica-reels-nube
   ```
