# LeadAgenda Enterprise

Aplicación Flask para gestión de prospectos y citas. Se puede ejecutar localmente o desplegar en Render con Gunicorn y un disco persistente para SQLite.

## Ejecución local

```powershell
.\.venv\Scripts\python.exe app.py
```

En una base local vacía, la cuenta inicial es `admin@agencia.local` / `admin123`.

## Publicación en Render

1. Crea un repositorio **privado** en GitHub y sube el código. No subas la base `database/agenda_marketing.db`; está excluida en `.gitignore`. Los datos locales no se copian al sitio publicado.
2. En Render, crea un **Blueprint** conectado a ese repositorio y usa `render.yaml`.
3. Cuando Render lo solicite, define `INITIAL_ADMIN_PASSWORD` con una contraseña única de al menos 12 caracteres. No la guardes en el repositorio. Render generará `SECRET_KEY`.
4. El servicio crea `admin@agencia.local` con esa contraseña la primera vez. El disco persistente está configurado en `/var/data`; revisa el plan y sus costos en Render.
5. Al terminar el despliegue, Render mostrará una URL `https://...onrender.com` que podrás abrir y compartir. La contraseña inicial no es `admin123`.
