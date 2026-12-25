<img src="icon.png" alt="" width="76">

# FaderOne v1.0.2

Controla Logic Pro desde el móvil mientras grabas en la cabina. El Mac ejecuta el puente MIDI y el móvil muestra los dos faders, los controles de transporte y el selector de pistas y buses. La conexión funciona en la red local.

## Empezar

1. Descomprime la versión completa. Si ya usabas FaderOne, detén la versión anterior con Ctrl+C. Conserva tus ajustes de Mackie Control.
2. En macOS con Python 3.12 o 3.13 abre **Iniciar.command**. La primera ejecución instala las dependencias en la carpeta local .venv.
3. En Logic Pro → Superficies de control → Configuración, añade Mackie Control si aún no lo tienes. Selecciona **FaderOne hacia Logic** como entrada y **FaderOne desde Logic** como salida.
4. Escanea el QR desde el móvil conectado a la misma red privada. La pantalla debe indicar **v1.0.2 STUDIO**. Si conservas el acceso directo anterior y la IP sigue igual, basta con volver a abrirlo.
5. Prueba en un proyecto vacío con una pista de audio mono, automatización Read y auriculares a volumen bajo. MON controla la I de la pista. Para escuchar a través de Logic, activa la monitorización software y desactiva la escucha directa de esa entrada en tu interfaz.

Para explorar la interfaz sin MIDI, abre panel.html en un navegador de escritorio. Las señales de la demo son simuladas. El medidor de pista en directo requiere mensajes de nivel de Logic. El máster controla la mezcla general y carece de medición estéreo independiente en este protocolo.

## Retroceso

En modo STUDIO, ⏪ conserva el retroceso Mackie y Stop lo detiene. Para usar los gestos, cierra el puente y abre **Iniciar-Gestos.command**. Comprueba que arriba pone GESTOS. Al mantener pulsado durante 430 ms empieza el retroceso. Al soltar se envía Stop. Si se pierde el contacto con el móvil, el Mac intenta detenerlo tras 1,2 segundos sin recibir la señal de pulsación.

Los dos gestos breves requieren asignación inicial. En Logic Pro → Comandos de teclado → Editar, busca cada orden y pulsa **Aprender nueva asignación**. Haz el gesto indicado, sal del aprendizaje y comprueba el resultado antes de configurar el siguiente. Evita reemplazar asignaciones existentes.

| Gesto en ⏪ | Orden que debes asignar | Puerto FaderOne Gestos, canal 16 |
|---|---|---|
| Un toque | Rebobinar un compás (Rewind) | CC 111 |
| Dos toques en 310 ms | Ir al inicio de la selección (Go to Selection Start) | CC 112 |

Selecciona únicamente el pasaje de la última toma para volver a su inicio. Si hay otro pasaje seleccionado, Logic usará ese pasaje. FaderOne no almacena la posición de cada grabación. Evita cualquier comando que descarte la grabación. Prueba los gestos con el transporte detenido. El mando bloquea el retroceso por gestos si recibe el indicador de grabación activa.

## Privacidad y soporte

El enlace y el QR permiten controlar Logic. No los incluyas en capturas, incidencias ni archivos publicados. Usa una red privada de confianza. El tráfico HTTP local no está cifrado. El secreto se genera en el Mac, fuera del repositorio. Para invalidarlo ejecuta `bash Iniciar.command --reset-link` después de detener el puente.

Consulta [LEEME.txt](LEEME.txt) para el arranque alternativo de MON, los ajustes de audio y los accesos directos. El proyecto es independiente de Apple y PreSonus. La compatibilidad de los controles depende de Logic y de las asignaciones del usuario.

## Pruebas

Con aiohttp instalado, ejecuta `python3 -m unittest -v`. Las pruebas usan MIDI simulado. Verifica los gestos en tu Mac antes de usarlos durante una sesión.

## Conexión en 1.0.2

El panel reabre la conexión al volver al primer plano y ofrece un botón Reconectar. Verde indica retorno MIDI reciente. Ámbar significa espera o ausencia de tráfico durante 30 segundos. Rojo indica pérdida de conexión con el puente. La falta de actividad MIDI por sí sola no prueba que Logic esté desconectado.

Mantener pantalla depende de Screen Wake Lock. La dirección HTTP local habitual requiere ajustar manualmente el tiempo de bloqueo del teléfono.
