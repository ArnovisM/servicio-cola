# Bitácora

## 1. Qué herramientas de IA usé y para qué

Utilicé principalmente Claude para el desarrollo del servicio. Antes de comenzar, preparé un prompt maestro con su ayuda, en el que definimos la forma de trabajar, las restricciones del proyecto, las fases y los criterios que debíamos cumplir antes de avanzar.

Desde el inicio le pedí que utilizara las Agent Skills de Addy Osmani y que se detuviera al finalizar cada fase para poder revisar lo realizado, entender las decisiones, responder preguntas sobre el código y aprobar los cambios antes de continuar.

La revisión del PR la hice inicialmente por mi cuenta y posteriormente utilicé Claude para validar mis observaciones. Para el acuerdo de trabajo, partimos de experiencias que he tenido laboralmente y de cómo me gustaría manejar un equipo de desarrolladores que utiliza IA.

También utilicé ChatGPT para tener una segunda opinión sobre el código, identificar posibles errores que Claude no había detectado, evaluar mejoras y organizar las notas de esta bitácora.

## 2. Prompts que me sirvieron

**Fragmento del prompt maestro con el que definí la forma de trabajar:**

> Trabaja por fases y detente al final de cada una. No avances sin mi "sigue".
>
> Al cerrar cada fase dame, en este orden:
>
> Qué hiciste y el resultado real de los comandos que ejecutaste.
>
> Las 2 o 3 decisiones importantes y la alternativa descartada.
>
> Tres preguntas de entrevista sobre ese código. Espera mis respuestas y corrígeme sin suavizarlo.
>
> No digas que algo funciona si no lo ejecutaste. Si no pudiste probarlo, dilo.
>
> Si una decisión mía te parece mala, dímelo antes de implementarla.

**Para corregir el contexto con el que estaba trabajando Claude:**

> Antes de avanzar, no queria que copiaras nada de ningun proyecto anterior debido a que este proyecto es nuevo, corrige eso y solo ten en cuenta lo que se hace en este nuevo proyecto y lo que se ha hecho en este nuevo proyecto, quiero que lo clasifiques como error tiyo debido a que no te pedi que hicieras eso, solo ten en cuenta los archivos existentes en este especifico folder, haz las consideraciones nuevamente en base a lo que unico que se supone que tienes este folder.

**Para corregir errores encontrados durante una segunda revisión:**

> Antes de responder a las preguntas revisé nuevamente el servicio. Las 72 pruebas pasan y estoy conforme con la arquitectura. Sin embargo, quiero que revises tres escenarios: readiness devuelve 200 cuando liveness devuelve 503, SQLite puede responder a lecturas mientras las escrituras están bloqueadas y el correlation_id generado cambia cuando un mensaje se reentrega sin ese identificador.
>
> Evalúa estos casos, explícame las alternativas y propón correcciones con pruebas antes de modificar el código. No aumentes innecesariamente el alcance del proyecto.

## 3. Qué me entregó mal o incompleto la IA y cómo me di cuenta

El primer error ocurrió antes de empezar el desarrollo. Al revisar las consideraciones iniciales de Claude, noté que estaba tomando información de una copia que tenía en otra carpeta de mi equipo, de la que incluso había copiado notas. En ningún momento le había pedido que hiciera esto, por lo que le pedí corregirlo y trabajar únicamente con los archivos y el contexto del reto.

Otro caso fue cuando el servicio ya tenía 72 pruebas pasando. Decidí revisar nuevamente el proyecto, esta vez con ChatGPT, y encontramos tres escenarios que las pruebas existentes no estaban contemplando: una inconsistencia entre los endpoints de salud, una validación insuficiente del estado de SQLite y un cambio en el identificador de correlación cuando se reentregaba un mensaje.

Más adelante, con 97 pruebas pasando, hice otra revisión con apoyo de ChatGPT y llevé cinco observaciones que Claude confirmó. Una de ellas era que el README aseguraba que los mensajes enviados a la DLQ no se perdían. Le pedí verificarlo y, al borrar esa cola con el servicio funcionando, el mensaje desapareció aunque el log decía que se había enviado a la DLQ. Se corrigió el README para explicar la garantía real.

También noté que Claude casi no estaba utilizando las skills como le había solicitado desde el inicio. Se lo hice saber y le pedí que realizara una nueva revisión apoyándose en las que considerara necesarias.

Algo que me quedó de estas revisiones es que tener todas las pruebas pasando no significa necesariamente que se hayan contemplado todos los escenarios importantes. También hay que cuestionar qué estamos probando y qué estamos dejando por fuera.

## 4. Qué decidí yo sin consultarle

Decidí utilizar las Agent Skills de Addy Osmani desde antes de comenzar el desarrollo. Consideré que era importante establecer una forma de trabajo con la IA en lugar de simplemente pedirle que resolviera el reto.

También decidí utilizar ChatGPT como una segunda herramienta de revisión para no depender únicamente del criterio de Claude, además de limitar el contexto al proyecto actual cuando identifiqué que estaba utilizando información que no correspondía al reto.

Para el acuerdo de trabajo propuse realizar reuniones semanales en las que una persona explica una automatización y, a la semana siguiente, otra la vuelve a explicar con sus palabras. Esta idea viene de una experiencia laboral en la que recibí automatizaciones desarrolladas por otro equipo y, a pesar de contar con documentación, tuve que entender realmente el código cuando comenzaron a presentarse incidentes.

Por eso considero importante que el conocimiento no se quede en una sola persona y que cualquier integrante del equipo tenga la capacidad de entender, mantener y modificar las soluciones, independientemente de quién las desarrolló o de si utilizó IA para hacerlo.
