# Cómo trabajamos con IA

Usa agentes todos los días. No me importa quién escribió el código: si lo entregas tú, respondes tú.

## Antes de abrir un pull request

Una vez hice con IA un clasificador de tickets. Leía los archivos, los clasificaba y parecía listo. Al revisarlo encontré que el archivo principal importaba uno de pruebas que se ejecutaba solo, y que nadie controlaba una respuesta vacía del modelo. Por eso, antes de abrir el PR:

- **Explícalo sin abrir el chat.** Qué hace, por qué así y qué pasa cuando falla. Si no puedes, no abras el PR.
- **Abre cada archivo que tu código importa** y di para qué está.
- **Pruébalo fallando:** una respuesta vacía, una inválida y la API caída. Deja esas pruebas en el PR.
- **Escribe en el PR qué probaste tú.** "El agente dice que funciona" no cuenta.

## Lo que no delegas nunca

- **Tocar producción.** El agente mira y propone; una persona autoriza. No le des permisos para hacer lo que no quieres que haga. Yo diseñé así un monitor de Orchestrator: consulta y alerta, pero no puede modificar nada.
- **Aprobar código.** Lo lee y lo aprueba una persona.
- **Decidir qué necesita el negocio.** Una respuesta puede ser técnicamente correcta y no servirle a nadie. Si tienes dudas, pregúntale a quien lo pidió, no al agente.

## Para que en seis meses alguien entienda esto

Me tocó recibir automatizaciones hechas por otro equipo. La documentación era clara y aun así no me bastó: las entendí resolviendo incidentes y siguiendo el código. Por eso:

- **Una hora cada lunes, una automatización.** La explica quien más la trabajó.
- **El lunes siguiente la explica otra persona**, con sus palabras y el código abierto. En esa semana le hace un cambio pequeño: así fue como aprendí yo. Vamos rotando.
- **Si te trabas en una parte, la anotamos** y empezamos por ahí la próxima vez. No es una falta.
- **La IA puede hacer el mapa del código, pero lo recorres tú.**

Cubrimos una cada dos semanas. No alcanza para todas, así que empezamos por las que más duelen si se caen.

## Si entregas rápido y bien, pero no sabes explicarlo

Te voy a preguntar, por ejemplo, por qué reintenta tres veces y no cinco. No necesito que memorices cada línea, pero "así lo dejó el agente" no es una respuesta.

- **Ese PR no se aprueba todavía**, aunque pasen las pruebas y el negocio esté contento. Revisas lo que no supiste explicar, me lo cuentas y seguimos.
- **Si en un mes sigue pasando, nos sentamos a ver por qué:** si te falta una base técnica, si confías demasiado en el agente o si es tu forma de trabajar. En tus siguientes entregas me explicas, antes de abrir el PR, las decisiones, los riesgos y lo que probaste.
- **Si aun así no cambia, te asigno cambios más pequeños**, hasta que puedas explicarlos completos.

Ir rápido está bien. Pero el día que falle, alguien tiene que saber por dónde empezar.
