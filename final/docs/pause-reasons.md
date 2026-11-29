# Motivo y origen de las pausas

La vista **En pausa** muestra el motivo y su origen. Tocar el texto del motivo
abre su explicación completa. Se admiten sensor de filamento, G-code, web,
pantalla e IA. Si no existe información suficiente, se muestra **Motivo no
informado / Origen no identificado**. No se deduce una causa a partir de un
sensor actualmente vacío, del último mensaje de consola ni del uso de WebSocket.

## Integración en una impresora real

Klipper publica `pause_resume.is_paused`, pero no un autor estándar. Para informar
el origen se proporciona [panel_pause_reason.cfg](../klipper/panel_pause_reason.cfg).
Este archivo añade macros; no reemplaza las macros de pausa, estacionamiento,
reanudación o cancelación de Mainsail, Fluidd o de la máquina.

1. Copia el archivo a la carpeta de configuración de Klipper e inclúyelo:

   ```ini
   [include panel_pause_reason.cfg]
   ```

2. Copia [jc_pause_reason.py](../klipper/extras/jc_pause_reason.py) a
   `klippy/extras/` en el anfitrión de Klipper y habilita:

   ```ini
   [jc_pause_reason]
   ```

3. Revisa y reinicia Klipper en reposo. El componente conserva los handlers
   existentes de pausa, reanudación y cancelación y envuelve sus transiciones.
   Registra los eventos de sensores antes de su pausa automática y comprueba
   que efectivamente iniciaron una pausa. No cambia `pause_on_runout`, el
   estacionamiento ni los movimientos de las macros existentes.

El componente permite reconocer un `PAUSE` ejecutado desde el archivo y evita
atribuir al sensor la retirada de filamento durante una pausa manual previa.
Usa las interfaces de comandos y los campos internos `cmd_from_sd`,
`runout_helper._runout_event_handler` y el almacenamiento de variables de macros
de Klipper. Su compatibilidad debe revisarse al actualizar Klipper; un sensor
incompatible se omite y queda registrado en el log, sin cambiar su protección.

El proyecto no contiene el `printer.cfg` de una impresora real y no lo modifica.

### Alternativa sin el componente Python

Esta alternativa no se combina con el componente Python. Para productores que envían una causa explícita, se pueden integrar solo las
macros. En `PAUSE`, después de `PAUSE_BASE` y dentro de la protección contra
pausas repetidas, añade:

   ```jinja
   JC_PAUSE_REPORT SOURCE={params.SOURCE|default('unknown')} REASON={params.REASON|default('manual')}
   ```

En `RESUME`, añade `JC_PAUSE_CLEAR` **después de la reanudación efectiva**.
   En `CANCEL_PRINT`, añádelo después de la cancelación efectiva. Añádelo también
   al inicio de `START_PRINT`/`PRINT_START`. Estos hooks son necesarios para que
   un reinicio de la pantalla no recupere el motivo de una pausa anterior.
   La macro de limpieza no actúa mientras Klipper siga pausado: una reanudación
   rechazada por temperatura o filamento conserva su diagnóstico.

No dupliques secciones `[gcode_macro PAUSE]`. Sin el componente, los sensores
automáticos y las pausas sin etiqueta pueden quedar sin identificar. Añadir
incondicionalmente un informe de sensor al `runout_gcode` no basta para demostrar
que inició la pausa: ese evento también puede ocurrir durante una pausa previa.

## Cómo informar cada origen

| Origen | Integración |
| --- | --- |
| Pantalla | El cliente descubre las macros y envía `JC_PAUSE SOURCE=screen REASON=manual`. |
| G-code | El componente identifica la ejecución desde el archivo. Para indicar un cambio de material, en el laminador o `M600` usa `JC_PAUSE SOURCE=gcode REASON=filament_change`. |
| Web | Usa un botón/macro que envíe `JC_PAUSE SOURCE=web REASON=manual`. También puede enviarse mediante `printer.gcode.script`. |
| IA | El servicio envía `JC_PAUSE SOURCE=ai REASON=ai_detection DETAIL="Posible fallo detectado"` mediante la API de G-code de Moonraker. |
| Sensor | El componente envuelve el callback real de falta/movimiento de filamento, conservando la pausa automática y comprobando que la máquina no estuviera ya pausada. |

El sensor pausa automáticamente **antes** de ejecutar `runout_gcode`. El componente
conserva ese orden, ejecuta el callback original y registra la causa si se pausó.
Retirar el filamento después de pausar manualmente conserva el motivo manual.

Un `PAUSE` externo sin parámetros, incluida una llamada estándar a
`printer.print.pause`, no identifica por sí mismo al autor. Para que el
botón estándar de una web o un servicio externo informe su identidad, su acción
debe pasar por la llamada etiquetada anterior o una integración equivalente del
servidor. No se atribuyen esas pausas automáticamente a «Web» o «IA».

Sin las macros, la pantalla conserva la compatibilidad y envía `PAUSE` con sus
parámetros de origen. Si observa la pausa y recibe el acuse HTTP, muestra
**Pausa solicitada / Solicitud desde pantalla**. La explicación distingue esta
solicitud de un motivo confirmado por el servidor, que tiene prioridad cuando
está disponible. Una respuesta perdida o rechazada no acredita ese origen.

## Contrato del registro

El objeto opcional `gcode_macro _JC_PAUSE_REASON` contiene una variable atómica
`event` con `active`, `sequence`, `source`, `filename`, `reason` y `detail`.
`sequence` crece con cada informe; `filename` debe coincidir íntegramente con el
archivo actual. El cliente valida tipos y tamaños, descarta deltas atrasados y
evita reutilizar secuencias de pausas anteriores dentro de la misma conexión.
Los informes explícitos se recuperan al reconectar en pausa. Los indicios locales
se descartan al desconectar, cambiar de trabajo o reanudar; no se restauran como
si fueran hechos persistidos.

La ventana para vincular una solicitud o un informe previo a la transición es
de 30 segundos. Un motivo ya vinculado se conserva durante esa pausa. El filtro
de timelapse sigue siendo independiente: una pausa transitoria no genera una
atribución automática a un usuario ni a una IA.

La variable `detail` acepta hasta 191 bytes en el cliente. Las macros limitan
su texto a 47 caracteres para respetar ese máximo incluso con Unicode de cuatro
bytes. El detalle se muestra al tocar el motivo; no se interpreta como G-code.

## Simulador y comprobaciones

Reinicia una instancia antigua con `tools/moonraker_mock.ps1 -Background -Restart`.
El simulador expone el mismo objeto y registra el origen de las pausas programadas
por cambio de color. Para probar un origen desde consola, durante un trabajo:

```powershell
python tools/moonraker_console.py pause --source sensor --reason filament_runout
python tools/moonraker_console.py resume
python tools/moonraker_console.py pause --source ai --reason ai_detection --detail "Posible fallo"
```

El endpoint de pruebas `POST /printer/print/pause` simula una pausa desde la web.
Esto es una capacidad del fixture, no información que garantice la API real.
`panel status` muestra `PANEL_PAUSE source=... confirmed=... reason=...`.
`panel test pause` ejercita la misma API tipada de la pantalla, exclusivamente
después de verificar que el destino es el simulador de este proyecto en 17125.

Las pruebas incluyen las reglas C++ de atribución, el componente con handlers
originales simulados (incluida retirada de filamento durante una pausa), plantillas Jinja con los
delimitadores de Klipper y su quoting real, ciclo pausa/reanudación/cancelación,
HTTP/WebSocket del fixture y las interacciones de la UI LVGL.

Con la pantalla conectada al simulador, se puede ejecutar la comprobación por
USB: `python tools/verify_pause_reasons_device.py --leave-paused`. Verifica la
identidad del panel y del servidor antes de iniciar un trabajo de pruebas,
comprueba los orígenes, la reanudación, el descarte de motivos viejos y la
recuperación al reconectar. No envía estas acciones a una impresora real.

Referencias del contrato externo:
[estado de pausa de Klipper](https://www.klipper3d.org/Status_Reference.html#pause_resume),
[orden del evento de falta de filamento](https://github.com/Klipper3d/klipper/blob/master/klippy/extras/filament_switch_sensor.py),
[plantillas de comandos](https://www.klipper3d.org/Command_Templates.html).
