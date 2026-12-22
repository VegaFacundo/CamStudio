# Cam Studio | Prueba pendiente en Windows 11

## Punto de partida

En el registro original, MFStartup y MFCreateVirtualCamera devolvieron S_OK. IMFVirtualCamera::Start devolvió 0x800401F9 (CO_E_ERRORINDLL). El mensaje sobre virtualización se obtuvo al interpretar los 16 bits inferiores como un error Win32. No identifica la causa del HRESULT de COM.

Las DLL x64 locales anteriores solo exportaban las tres funciones CamStudio. Se agregó la exportación DllGetClassObject en Debug y Release y se verificó con dumpbin. No se pudo contrastar la copia externa del log ni ejecutar Start en el equipo de desarrollo (Windows 10, compilación 19045). El resultado de Start en Windows 11 sigue pendiente.

## Orden de verificación

1. Compilar el proyecto C++ x64 Release con SDK de Windows 11 y después CamStudio.csproj en Release x64. Usar la carpeta completa del ejecutable, con FFmpeg, ambas DLL y el runtime de Visual C++. Comprobar con `dumpbin /exports CamStudioVirtualCameraW11.dll` que la copia instalada incluya DllGetClassObject.
2. Iniciar CamStudio.exe desde una ubicación estable y con permisos de lectura y ejecución para el servicio de cámara. Comprobar el registro de 64 bits en HKLM y HKCU, bajo `Software\Classes\CLSID\{7D8F6B31-4F53-4C5B-9123-7A5E44912011}\InprocServer32`. La ruta debe apuntar a esa DLL y ThreadingModel debe ser Both. El arranque mediante dotnet CamStudio.dll puede hacer que Environment.ProcessPath identifique a dotnet.exe al solicitar elevación.
3. Conectar Android. Registrar el HRESULT completo de Start y observar las trazas OutputDebugString del proceso de la app y de Frame Server. Buscar DllGetClassObject, Writer ready y Reader ready. Los printf de otro proceso pueden no aparecer en la consola de CamStudio.
4. Si la activación avanza pero no hay imagen, comparar PID, sesión y error de OpenFileMapping. El nombre actual no tiene prefijo de espacio global. Dos vistas con direcciones distintas pueden compartir datos, pero el mismo nombre en sesiones distintas puede resolver a objetos diferentes. El lector ahora pide solo lectura. Error 2 sugiere nombre o sesión incorrectos, o apertura prematura. Error 5 indica revisar permisos. No conceder acceso general ni suponer que basta con anteponer Global sin resolver permisos de creación y lectura.
5. Revisar el contrato de Media Foundation. La fuente implementa IMFMediaSource y el stream IMFMediaStream. Quedan por revisar IMFMediaSourceEx, IKsControl, IMFGetService e IMFMediaStream2, los atributos del stream y la emisión de MENewStream o MEUpdatedStream antes de MESourceStarted. El stream solo intenta abrir la memoria al construirse y entrega negro si la lectura falla. Comprobar además sincronización de lectura y escritura, cierre y reconexión.

**Criterio de cierre**. Start devuelve S_OK, otra aplicación abre la cámara y recibe movimiento real en 1280 × 720 a unos 30 fps. Repetir después de desconectar y reconectar. La vista previa WPF por sí sola no prueba el funcionamiento del proveedor.

Referencias de Microsoft sobre [errores COM](https://learn.microsoft.com/en-us/windows/win32/com/com-error-codes-1), [Frame Server](https://learn.microsoft.com/en-us/windows-hardware/drivers/stream/frame-server-custom-media-source), [espacios de nombres](https://learn.microsoft.com/en-us/windows/win32/termserv/kernel-object-namespaces) y [ejemplo de cámara virtual](https://github.com/microsoft/Windows-Camera/tree/master/Samples/VirtualCamera).
