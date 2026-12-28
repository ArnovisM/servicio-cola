# Cómo trabajamos con IA

Usa agentes todos los días. No me importa quién escribió el código: si lo entregas tú, respondes tú.

## Antes de abrir un pull request

1. **Explícalo sin abrir el chat:** qué hace, por qué así y qué pasa cuando falla. Si no puedes, no abras el PR.
2. **Abre cada archivo que tu código importa** y di para qué está.
3. **Pruébalo fallando:** una respuesta vacía, una inválida y la API caída. Deja esas pruebas en el PR.
4. **Corre `pre-commit run --all-files` y `pytest`.** Los dos tienen que pasar. No apagues una regla ni borres una prueba para lograrlo; si crees que sobra, explícalo en el PR.
5. **Escribe en el PR qué probaste tú.** "El agente dice que funciona" no cuenta.

Las reglas 2 y 3 salen de un clasificador de tickets que hice con IA. Parecía listo, pero importaba un archivo de pruebas que se ejecutaba solo y nadie controlaba una respuesta vacía del modelo.

## Lo que no delegas nunca

- **Tocar producción.** El agente mira y propone; una persona autoriza. No le des permisos para hacer lo que no quieres que haga.
- **Aprobar código.** Lo lee y lo aprueba una persona.
- **Decidir qué necesita el negocio.** Si tienes dudas, pregúntale a quien lo pidió, no al agente.

## Para que en seis meses alguien entienda esto

- **Una hora cada lunes, una automatización.** La explica quien más la trabajó.
- **Durante esa semana, otra persona le hace un cambio pequeño** y el lunes siguiente la explica con sus palabras y el código abierto. Vamos rotando.
- **Si te trabas en una parte, la anotamos** y empezamos por ahí la próxima vez. No es una falta.
- **La IA puede hacer el mapa del código, pero lo recorres tú.**

Lo hacemos así porque me tocó recibir automatizaciones de otro equipo con buena documentación, y aun así solo las entendí resolviendo incidentes y siguiendo el código. Cubrimos una cada dos semanas y empezamos por las que más duelen si se caen.

## Si entregas rápido y bien, pero no sabes explicarlo

Te voy a preguntar, por ejemplo, por qué reintenta tres veces y no cinco. No necesito que memorices cada línea, pero "así lo dejó el agente" no es una respuesta.

1. **Ese PR no se aprueba todavía**, aunque pasen las pruebas. Revisas lo que no supiste explicar, me lo cuentas y seguimos.
2. **Si en un mes sigue pasando, nos sentamos a ver por qué:** si te falta una base técnica, si confías demasiado en el agente o si es tu forma de trabajar. En tus siguientes entregas me explicas, antes de abrir el PR, las decisiones, los riesgos y lo que probaste.
3. **Si aun así no cambia, te asigno cambios más pequeños**, hasta que puedas explicarlos completos.

Ir rápido está bien. Pero el día que falle, alguien tiene que saber por dónde empezar.
