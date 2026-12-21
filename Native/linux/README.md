# Cam Studio para Debian

## Ventana de escritorio

Instalá las dependencias con `sudo apt install python3 ffmpeg python3-gi gir1.2-gtk-4.0 build-essential libswscale-dev`. Ejecutá `sh build.sh` y después `python3 -B gui.py`. Para agregar Cam Studio al menú del usuario ejecutá `sh install-menu.sh` desde la ubicación definitiva de la carpeta. La ventana propone 192.168.100.203 y puerto 5000. Editá ambos si cambia la red y pulsá Conectar. Desconectar libera la cámara.

La cámara virtual recibe 1280 × 720. Otro hilo toma el cuadro más reciente y lo reduce con libswscale a 416 × 234, hasta 20 veces por segundo. GTK recibe solo ese resultado. El indicador de fps mide la entrega de cuadros completos sobre los últimos 60, también en modo de vista previa. El formato anunciado por V4L2 puede ser 30 fps aunque el teléfono envíe menos. Si aparece “Solo vista previa”, revisá la sección 2 y reconectá. Usá la ventana o el receptor de consola de a uno.

Receptor de consola independiente de WPF. Usá el APK actual en una red privada de confianza. El teléfono escucha en TCP 5000 sin autenticación ni cifrado. Cerrá la app del teléfono al terminar. Desconectá primero la PC Windows para que haya un solo cliente.

## 1. Ver la cámara sin instalar un módulo del kernel

Copiá esta carpeta completa a la notebook. Si usás el ZIP, extraelo y abrí una terminal dentro de la carpeta que contiene camstudio.py. Usá una sesión gráfica local para la vista previa.

```sh
sudo apt update
sudo apt install python3 ffmpeg
python3 -B test_receiver.py
python3 camstudio.py 192.168.1.50
```

Reemplazá la IP de ejemplo por la que muestra Cam Studio en Android. Ambos equipos deben poder comunicarse por Wi-Fi. Si cambiaste el puerto, agregá `--port 5000` con el número correcto. Cerrá con Q o Ctrl+C antes del siguiente paso. Si el celular sigue ocupado, reiniciá la app.

## 2. Publicar una cámara en Debian

Usá Debian 12 o posterior con FFmpeg 5.1 o superior para la salida virtual. Compilá la biblioteca en la notebook. El paquete DKMS necesita cabeceras que coincidan con el kernel activo.

```sh
sudo apt install build-essential libswscale-dev "linux-headers-$(uname -r)" v4l2loopback-dkms v4l-utils
sh build.sh
v4l2-ctl --list-devices
lsmod | grep v4l2loopback
```

Si el módulo todavía no está cargado y /dev/video42 está libre, ejecutá lo siguiente.

```sh
sudo modprobe v4l2loopback devices=1 video_nr=42 card_label=CamStudio exclusive_caps=1
v4l2-ctl --list-devices
ls -l /dev/video42
```

Si ya hay un loopback disponible usá su ruta en lugar de /dev/video42. No descargues un módulo que esté usando otra aplicación. Los parámetros de modprobe se aplican al cargar el módulo. En la notebook Debian quedaron definidos estos archivos para los próximos arranques.

- `/etc/modules-load.d/camstudio.conf` contiene `v4l2loopback`.
- `/etc/modprobe.d/camstudio.conf` contiene `options v4l2loopback devices=1 video_nr=42 card_label=CamStudio exclusive_caps=1`.

Esto carga el dispositivo al arrancar. La transmisión solo empieza con Conectar. Verificá con `v4l2-ctl --list-devices` y `dkms status` después de actualizar el kernel.

```sh
python3 camstudio.py 192.168.1.50 --device /dev/video42
```

Esperá el mensaje de primer cuadro y después abrí la aplicación consumidora. Elegí CamStudio. Para comprobar la imagen desde otra terminal gráfica podés usar `ffplay -f v4l2 -i /dev/video42`. Con exclusive_caps el dispositivo se anuncia como cámara de captura cuando el productor está activo. Cerrá el receptor con Ctrl+C.

## Diagnóstico

- Si no hay conexión, verificá IP y puerto, permiso de cámara y aislamiento entre clientes Wi-Fi. El receptor termina después de 10 segundos sin recibir datos. La reconexión es manual.
- Si hay conexión pero FFmpeg indica que faltan SPS/PPS, cerrá ambos extremos y volvé a iniciar la app Android. Informá el modelo de teléfono y el log. El codificador puede empezar antes de la suscripción de Flutter.
- Si no hay cabeceras para el kernel activo, comprobá `uname -r` y `dkms status`. Si el kernel rechaza la firma del módulo, revisá la inscripción de la clave DKMS con Secure Boot según Debian. La vista previa no necesita ese módulo.
- Si falla el acceso al dispositivo, revisá `id`, `ls -l /dev/video42` y los permisos de sesión. Ejecutá el receptor como usuario normal. Si falla la negociación, cerrá otros productores y verificá que el dispositivo sea un loopback de salida.
- Para pedir ayuda incluí `cat /etc/debian_version`, `uname -rm`, `ffmpeg -version | head -1`, `v4l2-ctl --list-devices` y el error exacto. No incluyas credenciales.

## Contrato técnico

El cliente lee la cabecera big-endian de 16 bytes (longitud, PTS y flags) y envía solamente H.264 Annex B al decodificador. Limita cada paquete a 8 MiB. El modo virtual escala a 1280 × 720 BGR24, sin sincronización con los PTS de Android. camera.c implementa las tres funciones C que usa Native.cs y convierte a YUYV para V4L2. Solicita 30 fps y acepta el valor del dispositivo si no se puede configurar. Un productor por proceso. La biblioteca se genera junto al script. No se modifica la solución WPF.

Las pruebas de Python usan H.264 sintético y una salida simulada. Para validar V4L2 hacen falta los pasos de la sección 2. Ver también la [documentación de v4l2loopback](https://github.com/v4l2loopback/v4l2loopback) y [Secure Boot en Debian](https://wiki.debian.org/SecureBoot).
