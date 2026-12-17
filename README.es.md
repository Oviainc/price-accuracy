# Price Accuracy: Prix en Rayon Prouvé

![Price Accuracy](docs/banner.svg)

Un centinela de exactitud de precios entre la etiqueta del
estante, el folleto y la caja, para cadenas de
supermercados, farmacias y ferreterías. Tres precios
describen el mismo artículo, el precio del folleto, el
precio de la etiqueta del estante y el precio que cobra la
caja, y se apartan en silencio: una etiqueta nunca cambiada
al girar el folleto, una etiqueta cambiada a la cifra
equivocada, un archivo de caja que mantiene el precio
anterior durante toda una semana de folleto. El comprador
encuentra la diferencia primero, y bajo un código de
exactitud de precios de escáner, la tienda paga por ella.
Price Accuracy lee el folleto, las capturas de estante, los
registros de caja y los reclamos de la propia cadena, y
sostiene cada precio contra el precio del folleto en vigor
en esa tienda en esa fecha. Produce un **registro fechado**
(Markdown y JSON) y una **lista de seguimiento a tiendas**
para las correcciones aún abiertas.

Solo biblioteca estándar de Python. Solo local: archivos
que entran, archivos que salen, nada se envía a ninguna
parte, ningún sistema de punto de venta es llamado y
ninguna fotografía es leída.

## Qué verifica

| Verificación | Regla |
|---|---|
| Etiqueta de estante no conforme | Una captura de estante cuyo precio de etiqueta difiere del precio del folleto en vigor en esa tienda en la fecha de la captura se marca por la diferencia, con la dirección del desvío indicada |
| Sobrecargo en caja | Un registro de caja cobrado por encima del precio del folleto en vigor ese día se marca por la diferencia: dólares de sobrecargo probados |
| Cobro inferior en caja | Un registro de caja cobrado por debajo del precio del folleto en vigor se marca por la diferencia como margen que se fuga, totalizado en su propia línea y nunca mezclado con los dólares de sobrecargo ni de reclamo |
| Reclamo sin causa probada | Un reclamo registrado como pagado, para una tienda y un artículo cuyos registros de la fecha del reclamo muestran capturas o registros de caja y ningún desajuste en ninguno de ellos, se marca para revisión humana por el importe pagado, nunca acusado |
| Exposición abierta | Un sobrecargo probado en caja al que ningún reclamo registrado para la misma tienda y el mismo artículo responde dentro de la ventana de reclamo de 30 días se marca como exposición aún abierta, por los dólares mismos del sobrecargo, nunca sumado una segunda vez al total de sobrecargos |

El precio del folleto en vigor es el precio de la fila del
folleto cuya ventana cubre la fecha, ambos días frontera
incluidos, y cuyo alcance cubre la tienda. El precio
regular se registra como contexto y nunca se usa como
precio en vigor.

Regla de no invención: un registro que el folleto no puede
tarifar se reporta como **no verificado**, nunca marcado.
Una captura o un registro de caja fuera de toda ventana del
folleto para su artículo, una captura en una tienda que el
alcance del folleto excluye, un registro sin precio o sin
fecha: cada uno llega a la lista de no verificados con su
motivo, y un humano revisa esa lista antes de aprobar
cualquier corrección o respuesta a un reclamo.

## Correcciones probadas, reclamos y seguimientos

Una corrección cuenta solo cuando un registro posterior la
prueba. Una marca de etiqueta queda **corregida** cuando
una captura posterior, en la misma tienda y para el mismo
artículo, muestra la etiqueta al precio del folleto en
vigor en esa fecha posterior; una captura posterior que
sigue mostrando una etiqueta equivocada no corrige nada, y
tampoco una captura fuera de toda ventana del folleto. Una
marca de caja se corrige del mismo modo, con un registro de
caja posterior al precio correcto.

El diario de reclamos empareja cada reclamo con su
desajuste probado: un sobrecargo en caja para la misma
tienda y el mismo artículo dentro de la ventana de reclamo
de 30 días que termina en la fecha del reclamo, o un
desajuste de etiqueta en la misma tienda y para el mismo
artículo el mismo día del reclamo. Un reclamo pagado cuya
fecha los registros no cubren en absoluto no se verifica.
Un reclamo pagado con registros ese día y ningún desajuste
en ninguno de ellos se marca para revisión bajo la
verificación 4.

Las etapas de seguimiento cuentan desde la fecha en que un
punto se abrió: bajo 5 días, el punto permanece dentro de
la ventana de corrección y no se persigue; de 5 a 9 días,
etapa 1, **recordatorio**; 10 días y más, etapa 2,
**escalación**. La lista de seguimiento lleva los desajustes
de etiqueta no corregidos y las exposiciones abiertas,
agrupados por tienda, con una línea de borrador por punto
en inglés, francés y español. Los cobros inferiores no se
persiguen: la línea de margen pertenece a la oficina
central. Nada se envía: la lista es un borrador para una
sola aprobación humana.

## Formatos de entrada

Cuatro archivos, todos los formatos documentados campo por
campo en `price_accuracy/model.py`.

**CSV del folleto** (fila de encabezado requerida):

```
chain, sku, description, flyer_price, regular_price,
flyer_start, flyer_end, store_scope
```

- `store_scope`: `all` o vacío cubre cada tienda de la
  cadena; en caso contrario, nombres de tiendas separados
  por `;`, por ejemplo `Laval; Longueuil`. Un registro en
  una tienda fuera del alcance no tiene precio del folleto
  en vigor y no se verifica.
- Cuando dos filas para el mismo artículo cubren la misma
  fecha y tienda, gobierna la fila con el `flyer_start`
  más tardío.

**CSV de capturas de estante**:

```
chain, capture_id, store, sku, shelf_price, capture_date,
photo_ref
```

- `photo_ref` es la referencia de la fotografía de la que
  procede la captura. La v1 lee la fila, nunca la foto.

**CSV de registros de caja**:

```
chain, store, sku, till_date, till_price
```

**CSV de reclamos** (opcional):

```
chain, claim_id, store, sku, claim_date, amount, status
```

- `status` se conserva tal como fue registrado. Solo un
  reclamo cuyo estado se lee `paid` puede marcarse como
  pagado sin causa probada.

## Ejecución

```
python -m price_accuracy flyer.csv captures.csv till.csv \
    --claims claims.csv --out ./out --today 2027-01-21
```

`--claims` es opcional; sin ese archivo, cada sobrecargo
probado permanece como exposición abierta. `--today` fija
la fecha del registro y las etapas de seguimiento (por
defecto: la fecha real de hoy). Las filas se agrupan por
`chain`, y se escriben tres archivos por cadena: el
registro (`.md` y `.json`) y la lista de seguimiento
(`.md`).

Demo, sobre el libro ficticio en `samples/` (cadena «Marché
Verger», tres tiendas, una semana de folleto del 2027-01-07
al 2027-01-13 más la semana siguiente de registros de caja,
fecha de registro 2027-01-21):

```
python -m price_accuracy samples/flyer-sample.csv \
    samples/captures-sample.csv samples/till-sample.csv \
    --claims samples/claims-sample.csv \
    --out out --today 2027-01-21
```

Resultado: 12 filas de folleto, 12 capturas y 14 registros
de caja leídos en 3 tiendas y 12 artículos, con **8
marcas**: tres desajustes de etiqueta de estante (1,70 $ de
divergencia de precios: una etiqueta nunca cambiada desde
el precio regular anterior, una etiqueta cambiada a la
cifra equivocada, una etiqueta falsa el último día del
folleto), dos sobrecargos en caja que totalizan **1,60 $
probados**, un cobro inferior en caja que deja fugar
**0,30 $** de margen (anotado aparte, nunca dólares de
reclamo), un reclamo pagado sin causa probada (**5,99 $**,
marcado para revisión) y una exposición abierta de
**1,00 $**. De los 3 reclamos en el registro (15,57 $
pagados), 1 está emparejado con su sobrecargo probado y 1
permanece no verificado porque los registros no contienen
nada para su tienda, su artículo y su día. Dos correcciones
están probadas como corregidas, una etiqueta y una caja,
cada una por un registro posterior al precio correcto.
Cuatro registros permanecen no verificados: una captura en
una tienda que el alcance del folleto excluye, una captura
después del cierre de la ventana del folleto, un registro
de caja después del cierre de la ventana, y el reclamo no
cubierto. Tres seguimientos están vencidos: dos
escalaciones y un recordatorio.

Pruebas: `python -m unittest discover -s tests` desde este
directorio. 51 pruebas cubren los días frontera de las
ventanas del folleto y el alcance de tiendas, cada
verificación que se dispara, que calla y que llega a no
verificado, la separación de los cobros inferiores, la
prueba de corrección incluidos los casos aún falsos y fuera
de ventana, el emparejamiento de reclamos dentro y fuera de
la ventana de reclamo, las etapas de seguimiento en sus
días frontera, la validación de los cargadores, un libro
limpio sin ningún hallazgo, y las cifras de la demo
anterior, para que el README y el registro nunca puedan
apartarse.

## Límites honestos

- **Capturas en CSV solamente, ninguna lectura de fotos en
  la v1.** Las capturas llegan como filas que llevan una
  referencia de fotografía; la lectura por lotes de fotos
  de etiquetas de estante es una capa posterior, y nada en
  esta versión la simula.
- **Ningún flujo en vivo de punto de venta ni de
  planograma.** Los registros de caja llegan como una
  exportación CSV; nada se conecta a una caja, a un sistema
  de planograma ni a un sistema de producción de folletos.
- **Una cadena y una forma de ciclo de folleto en la v1.**
  Las reglas de ventana y alcance son la forma de folleto de
  una cadena por ejecución; una enseña que opera varios
  calendarios de folleto ejecuta la herramienta una vez por
  calendario hasta que lleguen los paquetes multicalendario.
- **Ninguna opinión legal sobre las obligaciones del código
  de exactitud de precios.** La herramienta reporta
  desajustes contra los precios mismos del folleto y
  registra los reclamos que la cadena registró; lo que un
  código de exactitud obliga a pagar a la cadena, y a quién,
  es una pregunta para la cadena y sus asesores, nunca para
  el registro.
- **Un humano aprueba cada corrección y cada respuesta a un
  reclamo.** La lista de seguimiento y el diario de reclamos
  son borradores y pruebas. El personal de la tienda hace
  las correcciones, y un humano responde a cada reclamo.
- **La exactitud vale solo lo que valen los registros.** Una
  captura tomada en el estante equivocado, o una exportación
  de caja que omite una tienda, reconcilia falso; el
  registro muestra su prueba por marca para que un humano
  vea exactamente sobre qué descansa cada marca.
- Las decisiones de precios, promociones y surtido
  permanecen en el minorista, nunca en la máquina.
