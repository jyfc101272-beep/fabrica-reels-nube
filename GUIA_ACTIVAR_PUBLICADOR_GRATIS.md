# Publicador Multi-Cuenta de Instagram Reels — \$0 Para Siempre (Sin Metricool ni Buffer)

Este repositorio ejecuta tu propio programador de Reels en la nube (**GitHub Actions + GitHub Releases + API oficial de Instagram con Instagram Login `graph.instagram.com`**):

- **Costo:** \$0/mes para siempre (repositorio público = minutos ilimitados en GitHub Actions + hosting HTTPS gratis en GitHub Releases).
- **Cuentas ilimitadas:** `@minuto90off`, `@ultimomensajeoff`, `@giroinesperadoof` y cualquier cuenta futura que agregues.
- **Sin Página de Facebook:** usa **Instagram API with Instagram Login** directo con tus cuentas profesionales.
- **Sin Mac encendida:** el workflow corre automáticamente cada hora (`:05`) y publica cualquier Reel cuya hora `not_before` ya llegó (zona horaria `America/Mexico_City`).
- **Auto-renovación de tokens:** workflow incluido cada 25 días para mantener vivos tus tokens de 60 días indefinidamente.

---

## Activación única (5 minutos en Meta Developers)

1. Entra a **https://developers.facebook.com/apps/** con tu cuenta de Meta y haz clic en **Crear app**.
2. Elige caso de uso **Otros** → tipo **Negocios (Business)** (o en el flujo nuevo elige **Administrar mensajes y contenido en Instagram**).
3. Dentro del panel de tu app, agrega el producto **Instagram** → entra a **Instagram → Configuración de la API con inicio de sesión de Instagram**.
4. En **Generar tokens de acceso**, haz clic en **Agregar cuenta** e inicia sesión con cada cuenta profesional que quieras automatizar (`@minuto90off`, `@ultimomensajeoff`, `@giroinesperadoof`), aceptando los permisos:
   - `instagram_business_basic`
   - `instagram_business_content_publish`
   - *(opcional para primer comentario automático)* `instagram_business_manage_comments`
5. Haz clic en **Generar token** al lado de cada cuenta y copia el token generado.

---

## Conectar cada cuenta en 1 solo comando (desde tu Mac)

En tu Terminal dentro de `/Users/jesusy./Desktop/fabrica de videos`, corre el asistente para cada cuenta (detecta el `USER_ID` automáticamente y guarda los secrets encriptados en GitHub sin tocar la web):

```zsh
# 1. Cuenta de Fútbol (@minuto90off — 10 Reels listos)
python3 fabrica/conectar_cuenta_ig.py --prefix IG_MINUTO90 --token "PEGA_AQUI_TOKEN_MINUTO90"

# 2. Cuenta de Chats 3D (@ultimomensajeoff — 7 Reels listos)
python3 fabrica/conectar_cuenta_ig.py --prefix IG_ULTIMOMENSAJE --token "PEGA_AQUI_TOKEN_ULTIMOMENSAJE"

# 3. Cuenta de Historia y Series (@giroinesperadoof — 7 Reels listos)
python3 fabrica/conectar_cuenta_ig.py --prefix IG_GIRO --token "PEGA_AQUI_TOKEN_GIRO"
```

*(Opcional para que los tokens de 60 días se renueven solos para siempre: crea un Personal Access Token clásico de GitHub con permiso `repo` y guárdalo con `gh secret set GH_SECRETS_PAT --repo jyfc101272-beep/fabrica-reels-nube`).*

---

## Cómo agregar nuevos Reels o nuevas cuentas en el futuro

1. Edita o crea un archivo en `colas_locales/<tu_cuenta>.json`.
2. Corre:
   ```zsh
   python3 fabrica/subir_cola_nube.py --all
   ```
3. Para disparar una revisión manual inmediata sin esperar al minuto `:05`:
   ```zsh
   gh workflow run publicar_reels_ig.yml --repo jyfc101272-beep/fabrica-reels-nube
   ```
