# Permiso para que los recuerdos salgan a la nube

Fecha: 2026-12-29. Estado: pendiente de aprobación.

## Para qué

Con un modelo en la nube, la ficha personal y los fragmentos para extraer recuerdos salen del
equipo, y hoy nadie lo pregunta: solo hay un aviso en el Centro. La persona debe decidirlo.

## Qué se pregunta

Un paso nuevo del primer arranque, «Sus recuerdos», entre «Una prueba» y el resumen:

1. **Aceptar:** los recuerdos pueden viajar al proveedor de nube.
2. **No:** y entonces elige entre
   - **Solo con modelos de este equipo:** se guardan y se usan únicamente cuando contesta un modelo
     local. Si contesta la nube, no viajan y esa respuesta no los conoce.
   - **Apagar la memoria:** no se guarda ni se usa nada nuevo. Lo ya guardado sigue en el equipo
     hasta que se borre.

El mismo ajuste se cambia después en Centro → Memoria.

## Reglas

- Preferencia `ajustes.memoriaNube`: `"aceptada"`, `"solo_local"` o sin contestar.
- **Sin contestar, omitido o con la preferencia ilegible vale `solo_local`:** nada sale sin un sí.
- Quien ya tiene D.A.R.K. instalado ve el paso en su siguiente arranque (sube `WIZARD_VERSION`).
- La pantalla no da por hecho que haya un modelo de nube (en el primer arranque casi nunca hay
  modelos aún): avisa en condicional, «Si maneja modelos en la nube, los recuerdos del asistente
  pasarán por la nube, a no ser que limite el uso de recuerdos exclusivamente a modelos locales».
- El texto dice el límite: el permiso cubre los recuerdos guardados. Lo que se hable en la
  conversación, incluida una respuesta local que cite un recuerdo, sigue yendo al proveedor de nube.

## Cómo se cumple

Elegido: **filtrar en el proveedor de nube**. El mensaje que lleva recuerdos se marca como privado;
`proveedores/llm/remoto.py` lo quita antes de enviar y el motor local lo conserva (sin la marca).
Así vale también cuando la nube falla y el turno cae al modelo local a mitad de la petición.

La extracción de recuerdos nuevos, sin permiso, usa solo el motor local; si no hay, los turnos
esperan en la cola.

Descartado:
- Decidir en el especialista según quién contesta primero: falla justo cuando hay respaldo.
- Forzar el modelo local cuando hay recuerdos: en CPU puede tardar minutos.

## Fuera de alcance

- Que la conversación en curso o los temas de sesión no salgan a la nube.
- Permisos por grupo de recuerdos.

## Cómo se comprueba

- Pruebas: la petición a la nube no lleva el bloque privado sin permiso y sí con él; la local lo
  lleva siempre; la extracción no toca la nube sin permiso; el paso nuevo se ofrece a quien ya
  completó el recorrido; textos en español, inglés y urdu.
- Con el modelo real y datos inventados: sin permiso, la nube no sabe el nombre; con permiso, sí.
- El paso nuevo, visto en pantalla.
