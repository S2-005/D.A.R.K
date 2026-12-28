# Espacio de recuerdos (interfaz)

Fecha: 27/12/2026. Estado: **prototipo aprobado; integrado en D.A.R.K. con mouse y gestos (acceso: cerebro en la zona de especialistas); falta probarlo con cámara**. Va después de la escritura
(`2026-12-27-memoria-escritura-design.md`).

## Lo que pidió el titular

- Recuerdos como puntos y conexiones, como una red neuronal, en un espacio con profundidad.
- Aspecto según la interfaz activa: puntos del color del teseracto o constelaciones de la nebulosa.
- Grupos separados por zonas: personales, trabajo, proyectos y demás.
- Zoom y giro en X e Y, con gestos y con mouse.
- Acercar mucho un punto transforma la vista en el recuerdo (título y descripción); alejar vuelve al espacio.
- Con mouse: pasar por encima muestra el título; clic hace lo mismo que el zoom.
- Agarrar un punto y alejarlo mucho lo borra. Al pasar el límite se pone rojo; si no llega, vuelve a su sitio.
- Al borrar, D.A.R.K. reorganiza las conexiones relacionadas.
- Con la mano solo se agarra con **pinza o puño**; la **mano abierta solo desplaza** por el espacio.
- **Ctrl+Z** deshace en cualquier momento mientras no se salga de la interfaz, con el aviso «Recuerdo restablecido».

## Propuestas mías, por confirmar con el prototipo

- El borrado definitivo se aplica al salir de la interfaz; hasta entonces el recuerdo solo queda oculto.
  (El borrado actual es físico y no se puede revertir.) Si D.A.R.K. se cierra antes, el recuerdo reaparece.
- Con mouse: arrastrar un punto lo mueve; arrastrar el vacío gira; rueda hace zoom.
- Una línea une dos puntos solo si hay una relación guardada entre ellos.

## Siguiente paso

Prototipo aislado en `prototipos/` con recuerdos inventados, antes de tocar el código de D.A.R.K.
