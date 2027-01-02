# bots-youtube — contexto para Claude

El dueño es "sorbepenes" (español, respuestas cortas y claras; cuando pida aprender algo, muchos pasos detallados).
Nada de pagar servicios; todo corre 100% en la nube (GitHub Actions, repo público = minutos ilimitados).

## Edits de coches (edits/)
Edits verticales 1080x1920 de coches renderizados en Blender 4.2 (Cycles CPU) que deben ser **indistinguibles de la realidad**.
Regla del dueño: si un modelo no es lo bastante bueno para verse real, NO se usa. NUNCA texto ni emojis en el edit.

- `blender_edit.py`: escena (estudio negro con piso pulido + HDRI de estudio solo para reflejos, o exterior con HDRI).
  Livery (`LIVERIES`), luces del coche (`luz_mat`), tomas (`toma()`), llantas apoyadas en el piso.
- `plan.py`: corta la música en el tramo con más energía y arma tomas al ritmo (ráfagas, flashes, punch).
- `montar.sh`: une tomas, grade (teal/calido/mono), viñeta, grano; final < 100 MB.
- `modelos.json`: modelos de Sketchfab aprobados/rechazados (solo CC BY / CC BY-SA, crédito en la descripción),
  `girar`, overrides `mats` y `estilos` (versiones modificadas investigadas de cada coche).
- Workflows: `edits.yml` (edit completo, render en paralelo por pedazos de 12 frames, ~2 h), `revisar_modelos.yml`
  (stills de revisión; inputs `tomas`, `livery=variado`, `variantes` JSON o `dump`), `remontar.yml` (re-montar sin re-renderizar).
- Resultados en la rama huérfana `renders`.

## Reglas aprendidas (no repetir errores)
- **REGLA #1 del dueño: CERO ERRORES. Nada se entrega sin verificar y probar** (código, .bat, links, renders, instrucciones).
  1. Antes: entender el objetivo, revisar TODAS las herramientas (shell, Actions, navegador, PC, búsqueda web) y comparar opciones.
  2. Investigar lo que no se sabe (versiones, APIs, límites) en vez de suponer.
  3. Probar cada pieza al hacerla (workflow de prueba con resultado conocido, p. ej. `probar_analizador.yml`; leer logs completos).
  4. Revisar casos raros: vacíos/NaN/None, Windows (UTF-8, rutas, archivos abiertos, CRLF), librerías nuevas, numpy en JSON, cuotas.
  5. Renders: mirarlos de cerca antes de enseñarlos. Links: solo reales y comprobados.
  6. Si falla: causa raíz, buscar el mismo error en todo el código, re-probar. Anotar aquí la lección.
  7. Al entregar: decir qué se probó y qué no.
  8. Antes de correr algo largo (horas): piloto con DATOS REALES (~20 casos) y revisar TODOS los campos y fotos a mano;
     las pruebas sintéticas no bastan (así se escaparon: no-edits en la lista, canciones vacías, Shazam saturado).
- Analizador (`edits/analisis/`): la búsqueda por vistas trae vlogs/videos musicales; filtrar SIEMPRE a edits de coches
  (palabras de coche + "edit" o ≥1.2 cortes/s, ≤70 s). YouTube bloquea descargas desde GitHub → se baja en la PC (.bat).
- Detector de cortes calibrado con nuestros edits (cortes reales del plan): AdaptiveDetector 2.6 solo veía 21% de los cortes
  cuando las tomas se parecen; 1.4 ve 97%. Los 1,933 edits se midieron con 2.6: la regla de cortes/s y beat hay que volver a medirla.
- IA gratis en Actions (nov 2026): GitHub Models está RETIRADO (30-jul-2026, responde "OK" texto plano); Gemini gratis NO tiene
  búsqueda en Google (grounding = 429) y Gemini 2.5 se apagó (16-oct-2026). Ni Sabías verifica el dato con cita literal de Wikipedia.
  Antes de usar cualquier API, buscar si sigue viva (no fiarse de lo que uno "sabe").
- Subidas (6-dic-2026, pedido del dueño): los edits de Nightshift Garage se suben SOLOS sin pedirle autorización. La tarea programada
  "Revisar y subir edits" (6:37 y 18:37 hora MX) revisa cada edit nuevo de cerca y sube los buenos; los malos NO se suben.
  Otros canales: nada se sube sin aprobación. El uploader de Clipazo (bot-youtube) está desactivado.
- Antes de usar un coche nuevo: investigar cómo se ve modificado/deportivo y llenar `estilos` en modelos.json.
- Revisar SIEMPRE de cerca: faros/calaveras (micas = vidrio transparente, solo brillan LEDs/DRL, direccionales y reversa
  apagadas, rojo puro sin rosa), reflejos de la pintura (no plástico, no lavada), llantas tocando el piso, cámara nunca dentro del coche.
- Realismo obligatorio (pedido del dueño): ciclorama curvo (sin línea de horizonte), softboxes con forma/degradado en los
  reflejos (tarjetas), orange peel + swirls en la laca, polvo en llantas y brake dust, huellas en el piso, ventanas que dejan
  ver el interior, llantas aplastadas con sombra de contacto (AO), ruedas delanteras giradas, DOF real, sin brillos quemados
  planos, acabado con grano + aberración cromática + viñeteo (post_foto.py en stills, montar.sh en video), JPG con EXIF.
- Música: canciones FAMOSAS en edits y monetizables (NCS con crédito; nada de canciones random), y SIEMPRE con drop fuerte.
  `plan.py` detecta el drop (salto de graves) y lo pone en la primera toma larga (flash + punch).
- Look estudio: exposición -0.5, luces x0.6, HDRI de estudio fuerza 1.0, AgX Punchy con livery.
- No meter contraseñas/tokens en webs; el dueño pega los secretos él mismo.

## Canal
Los edits van al canal **Nightshift Garage** (@nightshiftgaragecars, antes The Fact Bomb, channelId UC6GXUQtQ-lVfBJMBwoRAPDw).
Se sube con `subir.py factbomb ...` del repo privado bot-youtube (secret TOKEN_FACTBOMB). Logo y banner en `marca/`.
Crédito CC BY de cada modelo en la descripción de cada video. Las llantas reales vienen de "[FREE] Sport Tire Pack - by SDC"
(Sketchfab 07ffafa14c0348738edff992999511f9, CC BY): también va en el crédito.
- Llantas: `cambiar_llantas()` reemplaza las llantas del modelo por la del pack (ajuste radial talón→exterior + ancho);
  `ruedas_reales()` pone pasarruedas, calipers de color, disco de acero y los 4 rines iguales.
- Edits v2 (dic-2026): revisar SIEMPRE la hoja de cada edit aunque pase verificar_edit.py: así salieron tomas casi negras (AE86 panda:
  emblema/frente), la placa a pantalla completa (toma "emblema", ya quitada) y piso mojado (HDRI beach_parking, quitado).
  Renders de uno en uno: si hay otro run en fila, el montaje espera detrás de todos sus pedazos (FIFO). retocar.yml re-renderiza solo tomas malas.
- Ritmo (2-dic-2026, pedido del dueño): edits.yml corre solo 2 veces al día (6:17 y 18:17 UTC, concurrencia "edits-render": uno a la vez).
  Se suben solos tras revisión (bot-youtube: subir_nightshift.yml, input carpeta). Las subidas esperan en cola detrás de los
  pedazos de render (límite de 20 jobs de la cuenta) y pueden tardar horas en arrancar. limpiar_renders.yml (lunes)
  deja los últimos 20 edits y reescribe la rama renders. Si todas las canciones válidas se usaron en los últimos 10, se repite la más antigua.
- NCS exige cookie de invitado (sin ella 403) y da ~3 descargas por cookie: bajar con cookie nueva por canción + actions/cache "ncs-".
- Modelos sin bombillas (AE86): "luces_zona" en modelos.json hace brillar el reflector (blanco adelante, rojo atrás, solo arriba de z_min).
- Llantas aplastadas (2-dic-2026): el abombado movía cada vértice +-2.6 cm según de qué lado del centro estaba -> la banda se
  PARTÍA en dos en el piso (se vio en el reveal del AE86). Toda deformación debe ser continua (sin saltos por umbral). retocar.yml
  ya no cambia la exposición si la toma se re-renderiza con el mismo nombre.
- Llanta del pack descentrada (2-dic-2026): el centro salía del PROMEDIO de vértices (sesgado por las letras) -> piezas
  2-2.8 cm fuera del eje y el disco del costado se asomaba bajo la banda como "segunda llanta". Ahora cada pieza se centra por
  su bbox en el plano. diag_llantas.yml (DIAG_LLANTAS=1) lista lo que hay junto a cada rueda y guarda un still en renders/diag-*.
  Con la llanta bien centrada el AE86 ya no puede girar las delanteras sin chocar (DIRECCION -> 0).
- resultados.csv (2-dic-2026): notas con comas sin comillas rompieron el CSV y un script lo truncó y se subió. Escribir SIEMPRE con
  el módulo csv, validar (filas y columnas) ANTES de commit. Vistas públicas sin navegador: stats_videos.yml (YT_API_KEY).
- Horarios (2-dic-2026): los cron de ESTE repo no dispararon del 29-nov al 2-dic; volvieron solos el 3-dic. Causa no encontrada.
  Comprobar con runs?event=schedule. Las tareas programadas de Claude corren en sesiones aparte: lo que manden ahí no llega aquí.
- Coches (6-dic-2026, pedido del dueño): NUNCA repetir coche y SOLO coches modificados (body kit/widebody, alerón, bajo, camber,
  rines aftermarket, wrap/livery, etc.). edits.yml elige solo modelos con "modificado": true que no estén en historial ni "usado".
  El edit con más éxito (RWB, 1,073 vistas vs 16-67) es el único modificado.
- Look (6-dic-2026): subir la exposición (+0.1..+0.4 y gamma a mediana 85) dejó los edits lavados, planos y naranjas: el dueño
  dijo que bajó DRÁSTICAMENTE la calidad. Volvió el look de nov (exposición -0.15..-0.5, contraste 1.08-1.10, saturación 1.12-1.15,
  viñeta PI/5). Las métricas (nitidez/brillo) NO miden esto: comparar SIEMPRE lado a lado con los edits viejos antes de cambiar el look.
- Patinar (6-dic-2026): el dueño vio los coches "deslizándose como en hielo": travelling de lado con el coche quieto y ruedas
  sin girar, ruedas girando con el coche quieto (rueda_gira/rueda_lenta) y en exterior el piso del HDRI (infinito) no se mueve
  con la cámara. Ahora: estudio = cámara en arco alrededor del coche; exterior = cámara fija (paneo + zoom); sin ruedas girando.
- Alerón procedural (6-dic-2026): cajas + perfil hechos en código se vieron FALSOS (placas grises que reflejan el softbox,
  demasiado grande). No usar; poner alerones de modelos reales CC BY o coches que ya traen alerón.
- Revisión 6-dic-2026 (tarde): 20261206-0702 (AE86) y 20261203-1414 (911 Carrera 4S) NO se subieron: coche repetido. El 911 d01b
  ya salió como "Python Green" (1-dic) y no tenía "usado": true -> puesto. Solo d01b tiene "modificado": true: edits.yml va a fallar
  ("no quedan coches MODIFICADOS sin usar") hasta aprobar modelos modificados nuevos.
- 911 modificado (7-dic-2026): techo de carbono salió VERDE tornasol (la película camaleón y el metal se aplicaban también al
  carbono) y la toma "faro" del coche oscuro quedó negra (verificar_edit la frenó). Carbono ahora sin película ni metal; retocar.yml
  usa la exposición del look oscuro.
- Revisión 8-dic-2026 (mañana): 20261208-0112 (BMW M4 Widebody 6e325ec2) NO se subió: faros = plástico gris opaco con DRL naranja plano y
  mancha blanca plana en la toma "faro"; calaveras BLANCAS (no rojas) y reversa encendida; costado de llanta gris claro. Falta `mats` de luces en modelos.json.
- Revisión 8-dic-2026 (noche): 20261208-1400 (911 RWB Rauh-Welt 0e1f5e1c) NO se subió: faros = disco gris/blanco plano sin brillo aunque la toma es "faro_on", calaveras = panel BLANCO plano (no rojo) y las tomas "calavera" encuadran el alerón; falta `mats` de luces. 20261208-2308 (BMW M3 E92 Stance c35a14d8) falló verificar_edit (frames quietos 29% > 25%, exterior cámara fija).
- Revisión 9-dic-2026 (mañana): 20261209-1242 (GT-R R35 Liberty Walk 6c207e79) sin edit.mp4: el pedazo render (17, 1-12) murió a las 3 h y montar.sh cortó (tomas 15.398s vs plan 15.790s). Lanzado retocar.yml run 48304537674 (toma 17 "faro"); OJO: el modelo no tiene `mats` de luces (mismo fallo que M4/RWB).
- Revisión 9-dic-2026 (noche): 20261209-1737-retoque (GT-R R35 LB 6c207e79) NO se subió: falló verificar_edit (frames negros 297-299, toma rueda que se va a negro) y luces de caricatura (DRL cian plano, calaveras rojo/blanco planas tipo "ojo"), edit muy oscuro. Falta `mats` de luces en modelos.json antes de re-renderizarlo.
- Revisión 10-dic-2026 (mañana): 20261210-0728 (GT-R R35 LB 6c207e79, 3er intento) sin edit.mp4: 5 pedazos render llegaron a 6 h y se cancelaron (tomas 13.8s vs plan 15.8s); edits.yml lo vuelve a elegir porque no tiene "usado" ni `mats` de luces. 20261210-1136 (240Z Rocket Bunny 2e8630e7) NO se subió: falló verificar_edit (frames quietos 31.7% > 25%, exterior cámara fija) y en la hoja hay tomas casi negras de lámina sin nada (close-ups de panel) y todo muy oscuro.
- 7..10-dic-2026: NINGÚN edit se subió en 3 días: los modelos modificados nuevos no traían `mats` de luces (faros grises planos,
  calaveras blancas), exterior con cámara fija = >25% frames quietos, pedazos de 6 h en modelos pesados (R35 LB 1.2M caras) y
  edits.yml volvía a elegir el mismo coche fallado. Ahora: "revisar_luces": true bloquea el coche hasta configurar sus luces
  (revisar_modelos.yml variantes=dump lista los materiales), exterior con paneo >=0.7 m + zoom 1.3x.
- Luces 10-dic-2026 (stills faro_on/calavera_on de 10 modelos): solo BMW M3 E92 Stance (ojos de ángel + calavera roja) y
  Ferrari 488 Pista wb (LEDs + aro rojo) se ven reales. RWB/M4/E30: faros y calaveras planos (gris/salmón); Supra GT300,
  240Z, E34, 350Z: frente/atrás invertidos en las tomas de luces; Evo IX: calavera sin luz. Siguen con "revisar_luces".
- apt transitorio (10-dic-2026): 2 pedazos del M3 murieron en "apt-get update/install" (exit 100, mirror de GitHub falló un
  momento), no por el edit. Ahora todos los workflows reintentan apt 3 veces (sleep 15). Si un pedazo igual muere, retocar.yml.
- Revisión 10-dic-2026 (noche): 20261210-2204 (M3 E92 Stance) salió sin edit.mp4 (2 pedazos muertos por apt, tomas 15.0s vs 15.8s); retocar.yml lo rehízo como 20261211-0126-retoque, pasó verificar_edit y revisión de cerca -> SUBIDO https://youtube.com/shorts/0ezJYUvIDYk ("usado": true).
- Runners (11-dic-2026): un edit abre 20 pedazos a la vez y satura las 20 máquinas de la cuenta -> la subida del M3 (repo
  bot-youtube) quedó en cola horas detrás del render del 488. Puesto max-parallel: 18 en edits.yml para dejar 2 libres.
- Duplicado (11-dic-2026): el M3 se subió DOS veces (0ezJYUvIDYk a la 1:28 por una tarea; 702daCGfdV8 a la 1:56 por otra) porque
  varias tareas encimadas subieron la misma carpeta. Arreglo: subir_nightshift.yml ya no sube si hay un video con el mismo
  título subido hoy (subir.py hoy). Para quitar un duplicado sin borrarlo: ocultar_video.yml (subir.py privar <id> private).
- Token solo-subir (11-dic-2026): TOKEN_FACTBOMB tiene scope youtube.upload, NO puede editar/borrar videos (403 insufficient scopes).
  privatizar.yml/ocultar_video fallan. Para quitar un duplicado: el dueño lo borra en YouTube Studio, o reconecta el token con
  scope youtube.force-ssl (lo pega él). Por eso el guard anti-duplicado en subir_nightshift es la defensa real.
- Frame 0 negro (11-dic-2026): el gancho "calavera_on"/"faro_on" arrancaba con luces al 0% y coche oscuro -> frame 0 negro
  (verificar_edit: media 7). La curva de "enciende" ahora arranca al 40% (no 0): el primer frame ya muestra las luces.
- Frame negro vs moody (11-dic-2026): verificar_edit tiraba ganchos oscuros CON la luz encendida (media 7 pero std 17 y calavera
  roja brillando). Ahora un frame es "negro" solo si media<6 Y p99<60 (sin ninguna luz clara); frame 0 pasa si media>20 O p99>=60.
  Una toma de calavera/faro apagada que queda negra (sin luz) SÍ se re-renderiza (ej. toma "calavera" plana -> "calavera_on").
- Revisión 11-dic-2026 (mañana): Ferrari 488 Pista wb (16c28f5b) NO se subió: 20261211-0604 y 20261211-0832-retoque fallaron verificar_edit
  (frame 0 negro, con el criterio viejo) y 20261211-1022-retoque sin edit.mp4 ("FALTA la toma 1"): retocar.yml se lanzó con base_run = otro
  retoque (48727330524), que solo guarda las tomas que re-renderizó. base_run SIEMPRE = run original de edits.yml (aquí 48671661260) con
  TODAS las tomas a cambiar juntas; retocar.yml ahora lo rechaza al inicio si base_run no es de edits.yml.
- Revisión 11-dic-2026 (tarde): 20261211-1530 (Ferrari 488 Pista wb 16c28f5b, render COMPLETO de edits.yml 48752556284 con faros al 40% + verificar relajado)
  pasó verificar_edit y revisión de cerca (gancho frame 0 calavera roja encendida, pintura glossy real, LEDs, RAYS + calipers rojos, Pirelli, sin
  patinar, loop OK) -> SUBIDO https://youtube.com/shorts/H8L8cctcE8M ("usado": true). Fue el 2º video del día (1º = M3 0ezJYUvIDYk). El retoque
  48764267674 quedó redundante (usar el edit completo de edits.yml cuando existe, no re-renderizar tomas de más).
- Revisión 11-dic-2026 (noche): 20261211-1746-retoque (Ferrari 488 Pista wb 16c28f5b) NO se subió: coche repetido (ya salió H8L8cctcE8M). edits.yml 48898980759 falló en plan: "no quedan coches MODIFICADOS sin usar" (los 9 restantes tienen "revisar_luces"); no habrá edits hasta configurar `mats` de luces de alguno.
- Luces a mano (14-dic-2026): `mats` en modelos.json acepta "faro", "drl", "calavera", "faro_calavera" (blanco adelante/rojo atrás por
  posición), "mica", "mica_roja", "apagar" y "fuerza" {grupo: valor}; manda sobre luz_mat (log LUZOVR). El dump (variantes=dump) ya da
  posición x/z y cuántos objetos están adelante/atrás. Supra GT300, 240Z, E34, 350Z y M4 tenían frente/atrás al revés -> "girar": true.
  E30 Pandem desbloqueado: calavera roja 2.0 + mica roja oscura (rojo claro con luz = salmón), faros sin emisor -> "evitar" faro_on/faro.
  350Z RB: calavera bien, faros = huecos negros (sin emisor) y frente muy oscuro; sigue con "revisar_luces". GT300/240Z/Evo/RWB/E34/M4
  siguen bloqueados (faros sin emisor o atlas de textura). Llanta trasera vista de atrás se ve gris clara/lisa (revisar en la hoja).
- Revisión 15-dic-2026 (madrugada): 20261215-0347 (E30 Pandem 776628e5, edits.yml 49377605280) pasó verificar_edit pero NO se sube: las llantas
  TRASERAS salen beige/gris claro tipo yeso y rin opaco (tomas 9 linea, 12 perfil, 14 trasera); las delanteras (llanta del pack) se ven bien.
  Causa (diag_llantas): "RINES iguales" ponía UN material (rim_C_2) a TODAS las piezas traseras, incluida la llanta del modelo
  (material Wheel1A, sin "tire" en el nombre) y el labio cromado. Arreglo: cada pieza trasera copia los materiales de su pareja
  delantera de la misma forma (medidas + distancia al centro, tolerancia 6 cm); si no hay pareja, lo de antes. Verificado con still
  diag-20261215-0410 (llanta negra con dibujo + labio cromo). retocar.yml 49461151516 rehace tomas 1,3,6,8,9,12,14.
- Cola de concurrencia (15-dic-2026): edits.yml programado (disparado 01:50) esperó detrás del render del E30 y arrancó a las 03:47 con el main
  de las 01:50: historial sin el E30 -> volvió a renderizar el E30 (49441709987, con el bug de llantas traseras) y bloqueó al retoque.
  Arreglo: el job plan hace checkout del main ACTUAL y render/montar usan ese sha (needs.plan.outputs.sha).
- Revisión 15-dic-2026 (mañana): 20261215-1054 (= run duplicado 49441709987, E30 con código viejo) NO se sube: mismas llantas traseras
  beige. El E30 bueno será la carpeta *-retoque de retocar.yml 49461151516 (arrancó 10:54 UTC, ~2.5 h).
- Revisión 15-dic-2026 (tarde): 20261215-1419-retoque (E30 Pandem, retocar 49461151516) pasó verificar_edit y revisión de cerca (llantas traseras
  negras con dibujo + BBS con labio cromado, calavera roja, sin tomas negras) -> SUBIDO https://youtube.com/shorts/tJZcEy9YQVE ("usado": true).
  Se dispararon DOS subidas a la vez (otra sesión 14:19:58 y esta 14:20:22): el guard "subir.py hoy" frenó la segunda. Ya no quedan
  coches modificados libres: edits.yml fallará hasta configurar luces de otro (350Z RB es el más cercano: calavera OK, faros sin emisor).
- Sin coches 15..20-dic-2026 (5 días sin subir; el dueño: "SIEMPRE 2 al día"): edits.yml excluía PARA SIEMPRE todo coche del historial aunque se
  hubiera rechazado, y nadie aprobaba coches nuevos. Ahora el historial solo bloquea 48 h ("usado"/"rechazado": true = fuera para siempre),
  hay 3er render de colchón (12:17 UTC) y hay que tener SIEMPRE >= 6 coches modificados listos (sin "revisar_luces").
  20-dic: búsqueda grande (busquedas/20261220-2045.json) + stills de 30 (revision-20261220-2217): aprobado Camaro LS-DC (listo) y 11 más con
  "girar" (el reveal salía por atrás) + "revisar_luces" hasta verificar luces: 650S LB, Hoonicorn, NSX-GT, Lexus SC GT500, Huracán GT3, R34 GT500,
  GT-R SDC, Evo X TA, Viper ACR, Silvia Tokyo, RX-7 VeilSide (calavera rosa: falta mica_roja). Rechazados: RB S14 y NSX wb (blanco plano sin textura),
  S15 LB (camuflaje facetado), Chiron wb (coche inclinado/cámara rota), GT-R GT3 vecarz (textura sucia). 350Z RB: rines/llantas negras invisibles y faros
  tapados de blanco -> no usar. Verificado con girar (revision-20261220-2320): LISTOS Hoonicorn y Silvia Tokyo (evitar faro), Huracán GT3
  (evitar calavera: la toma encuadra la ventila). Siguen con revisar_luces (luces oscuras, faltan mats): R34 GT500, 650S LB, NSX-GT, Lexus SC,
  Viper, Evo X, GT-R SDC (+ panel blanco atrás), WRX, Aventador LB, 296 GT3. Rechazados marcados "rechazado": true en modelos.json. Sketchfab da 429 si bajan muchos a la vez (6 stills sin modelo: CAR vacío -> "min() arg is an empty sequence").
- Revisión 21-dic-2026 (mañana): 20261221-0453 (Camaro LS-DC e9c677d1) NO se subió: falló verificar_edit (frames negros 72-77 = toma "rueda" 3 se va a negro). 20261221-1228 (Huracán GT3 EVO2 f8a58f11) pasó verificar_edit y revisión de cerca -> subido.
- Revisión 21-dic-2026 (noche): 20261221-2118 (Camaro LS-DC e9c677d1, edits.yml 50834111297) sin edit.mp4: el pedazo render (16, 1-12) murió ("runner lost communication", 1 h) y montar cortó (tomas 16.23s vs plan 16.63s). edits.yml 50899114264 lo re-renderiza (3er intento; pedazos ~2 h c/u).
- Revisión 22-dic-2026 (madrugada): 20261222-0415 (Camaro LS-DC, edits.yml 50899114264, 3er render) NO se subió: falló verificar_edit (frames negros 46-50 y 450-469 = tomas "rueda" del lado izquierdo (sin lado der) se van a negro; la rueda der sí se ve). Resto del edit bien. retocar.yml 50970826525 cambia toma 1 -> faro y 15 -> perfil.
  Causa de los 4 Camaros seguidos: el historial solo se escribía si el edit PASABA -> el plan siguiente volvía a elegir el coche fallado (y prioridad 1). Ahora el paso Historial corre también si falló (!cancelled()); cancelado el 4o render (50937741639) y puesto el Camaro a mano en historial.json.
- Revisión 22-dic-2026 (mañana): 20261222-0704-retoque (Camaro LS-DC e9c677d1, retocar 50970826525) pasó verificar_edit y revisión de cerca -> SUBIDO https://youtube.com/shorts/6o4GePljXUg ("usado": true).
- Revisión 22-dic-2026 (noche): 20261222-1831 (Silvia S14 Tokyo dfd2d519, edits.yml 51077252156) sin edit.mp4: Blender se cayó (crash tras importar el glTF) en 4 pedazos
  (tomas 2, 7, 8) y el paso salió OK con mp4 de 48 bytes ("| tail" ocultaba el error) -> montaje "moov atom not found". Ahora edits/render_toma.sh valida la salida
  (mp4 con moov / jpg >= 1 KB) y reintenta Blender 3 veces (edits.yml y retocar.yml). Silvia: retocar.yml con base_run 51077252156 tomas 2,7,8.
- Revisión 22-dic-2026 (noche): 20261223-0229 (Hoonicorn 6d357b4c, edits.yml 51148156938) pasó verificar_edit y revisión de cerca -> SUBIDO https://youtube.com/shorts/1ukzFbLRF3o ("usado": true). Retoque Silvia = retocar.yml 51228645244 (en cola detrás de edits.yml 51195020390).
- 23-dic-2026: edits.yml 51195020390 falló en plan ("no quedan coches MODIFICADOS sin usar"): el único listo es la Silvia (retoque en curso); los otros 18 tienen "revisar_luces". Sin edits nuevos hasta configurar `mats` de luces de más coches.
- Revisión 23-dic-2026 (mañana): 20261223-0433-retoque (Silvia S14 Tokyo dfd2d519, retocar 51228645244) NO se subió: falló verificar_edit (frames negros 28-35 y 80-81 = tomas "rueda" 1 y 3 casi negras; la 9 también oscura). Mismo fallo que el Camaro: las tomas "rueda" salen negras en coches oscuros (falta arreglar plan.py/toma rueda). retocar.yml 51334337328 (base 51077252156): 1->perfil, 3->frente34, 9->perfil + re-render 2,7,8.
- Revisión 23-dic-2026 (noche): 20261223-1448-retoque (Silvia S14 Tokyo dfd2d519, retocar 51334337328) pasó verificar_edit pero NO se subió: rines/llantas = agujeros negros sin detalle en TODAS las tomas (reveal, linea, perfil; ni rin ni caliper visibles) y faro = disco blanco plano en el reveal. edits.yml 51348624729/51413901438/51459830143 fallan: "no quedan coches MODIFICADOS sin usar" (configurar `mats` de luces de otros coches).
- Revisión 24-dic-2026 (noche): sin edits nuevos. edits.yml 51599304985 falló "no quedan coches MODIFICADOS sin usar"; 51647121568 volvió a elegir la Silvia (dfd2d519, ya rechazada: rines negros; el bloqueo de 48 h venció) y falló en plan.py: AssertionError toma_min_s 0.367 < 0.4 (canción DANÇA DO VERÃO, 136 BPM). Falta marcar la Silvia "rechazado" o arreglarla y configurar luces de más coches.
- Si algo falla, se ARREGLA (24-dic-2026, pedido del dueño): no basta con reportarlo. La tarea programada ya lo trae en su paso 7.
- Arreglos 25-dic-2026: (1) plan.py medía el beat PROMEDIO y salían tomas de 0.367 s: ahora mide los beats reales en frames (probar_plan revisa la
  misma fórmula que edits.yml). (2) Llantas beige = polvo al 100%: `polvo_llanta` 0.22. (3) Tomas "rueda" negras: softbox RellenoRueda del lado de la
  cámara + `mats.rin_acabado` para rines de textura negra. (4) El forro del pasarruedas se salía de la salpicadera (296, RX-7): recortado +
  `mats.sin_pasarruedas`. (5) Luces en textura: `calavera_tex`/`faro_tex`/`faro_calavera_tex`; micas rojas `mica_roja_on` (0.1-0.3; 0.7 = panel plano);
  `prisma` para discos rojos lisos. (6) bajar_modelo.sh reintenta con el 429 de Sketchfab. (7) Los stills de revisar_modelos salen ya igual que el edit.
  LISTOS: RX-7 VeilSide, R34 GT500, Aventador LB, NSX-GT, 296 GT3. Bloqueados: Silvia (rines), Viper (rosa, faro de ojo), 650S (logos pixelados), WRX (falta still).
- Un edit rechazado por culpa del coche se marca "revisar_luces" el mismo día: el historial solo lo bloquea 48 h (Silvia se re-renderizó el 24-dic).
- Máquinas caídas (25-dic-2026): "runner lost communication" mató el pedazo (3, 1-12) del RX-7 tras 2 h (igual que R35 y Camaro). Ahora edits.yml tiene el
  job `rescate`: si muere un pedazo, lanza solo retocar.yml con esas tomas (edits/rescate.py). Pedazos de 6 frames en vez de 12 (tardaban hasta 4 h).
  20261225-0419 (Silvia) NO se sube: coche bloqueado y frames negros. probar_plan con canciones reales: 960 de 960 planes OK.
- Revisión 25-dic-2026 (mañana): 20261225-1317-retoque (RX-7 VeilSide 25c8f83e, base 51717343484 + toma 3 rehecha) pasó verificar_edit y revisión de cerca -> SUBIDO
  https://youtube.com/shorts/De9tac2miYs ("usado": true, JDM Legends #4). Primer edit con los arreglos de llantas/luces/pasarruedas: comparar el look de los siguientes con este.
- Revisión 25-dic-2026 (noche): 20261225-1927 (R34 GT500 1a42d6f4, edits.yml 51791288279) pasó verificar_edit pero NO se subió: tomas calavera/calavera_on (gancho) a 85-100 mm
  enseñan la mica facetada (modelo low-poly atrás) y calcas pixeleadas a pantalla completa; la cenital salió SALMÓN: montar.sh subía gamma 1.37 porque el piso gris (>12)
  hacía mediana 20 aunque el coche estaba bien expuesto. Arreglo: el rescate de tomas oscuras ahora exige también p95 < 120 (probado: piso gris ya no sube, toma oscura sí).
  retocar.yml (base 51791288279): 0 y 15 -> trasera, 5 -> linea, 11 -> rueda (+ re-montaje con montar.sh nuevo).
- Revisión 25-dic-2026 (noche): 20261226-0136 (Aventador LB 94a4c0fc, edits.yml 51831372966) pasó verificar_edit y revisión de cerca (calaveras LED rojas, Forgiato + Pirelli,
  reveal real) -> SUBIDO https://youtube.com/shorts/rCqx_rKcXUk ("usado": true). Retoque R34 = retocar.yml 51878563271 (en cola detrás de edits.yml 51861044074).
- Pocos coches (25-dic-2026 noche): listos solo NSX-GT, 296 GT3 y R34 (retoque). Dump de materiales (revisar_modelos 51878793131): Silvia rines = Material.025/029 negros
  (candidatos a `rin_acabado`), Evo X TA trae tail_light/revese_light/lamp emisivos, Lexus SC430 = todo en atlas de textura. Stills calavera_on,faro_on,reveal34,trasera,rueda
  de los 3 en revisar_modelos 51878807421 (renders/revision-*): FALTA mirarlos y desbloquear (los artifacts no se pueden bajar desde la sesión: usar la rama renders).
- Revisión 26-dic-2026 (mañana): 20261226-1008-retoque (R34 GT500, retocar 51878563271) y 20261226-0833 (Ferrari 296 GT3, edits.yml 51861044074) pasaron verificar_edit y revisión
  de cerca -> SUBIDOS https://youtube.com/shorts/8RDespXdCKU (JDM Legends #5) y https://youtube.com/shorts/oxHTBPugK98 ("usado": true). El cron de 06:17 UTC no disparó
  (otra vez): lanzado edits.yml 51949556433 a mano (NSX-GT, último coche listo). Revisados stills revision-20261226-0249: Lexus SC430 = muy real pero calaveras/faros apagados
  (atlas) -> probando calavera_tex/faro_tex; Evo X TA = reversa blanca plana, faro de disco blanco, rin con textura oxidada -> mica en reversa, rin_acabado bronce, evitar faro.
  Silvia: Material.025/029 abarcan toda la rueda (llanta+rin), no sirven para rin_acabado -> sigue bloqueada. WRX: bloqueado por pintura/salpicadera, no por luces.
- Gancho sin luces (26-dic-2026): si faro_on y calavera_on están en "evitar", plan.py caía a HOOKS y ponía el gancho EVITADO (probado: salía calavera_on).
  Ahora el gancho es trasera/frente34 (push-in, como el R34 subido) y antes del loop va un detalle. Probado con audio sintético: 60/60 planes OK y ninguna toma evitada.
  Ojo: evitar los 4 (faro_on,faro,calavera_on,calavera) deja solo rueda/linea y plan.py falla (máx 4 por tipo): para coches sin luces evitar SOLO los ganchos.
  Lexus SC430 GT500: LISTO con evitar faro_on,calavera_on (close-ups apagados se ven reales). Evo X TA: LISTO (lamp+revese_light como mica, rin_acabado bronce; revision-20261226-1445).
- Revisión 26-dic-2026 (noche): 20261226-1928 (NSX-GT GT500 81e93a17, edits.yml 51949556433) pasó verificar_edit y revisión de cerca (reveal real, rines + calipers rojos, faros LED en carcasa negra)
  -> SUBIDO https://youtube.com/shorts/Ul7lswAwoJw (JDM Legends #6, "usado": true). Ojo: en el gancho calavera_on la mica roja NO cambia al "encender" (rojo medido igual en frames 0/14/27): se ve real pero sin efecto.
  Quedan listos solo Lexus SC430 (renderizando, edits.yml 51984296976) y Evo X TA: stills revisar_modelos 52033079451 (RWB, GT300, Evo IX, M4, E34, R35 Tuning) para desbloquear con gancho abierto.
- Revisión 27-dic-2026 (madrugada): 20261227-0044 (Lexus SC430 GT500 ec57a69a, edits.yml 51984296976, gancho frente34) pasó verificar_edit y revisión de cerca -> SUBIDO
  https://youtube.com/shorts/nZ8UTMWETVU (JDM Legends #7, "usado": true). El título salió con "| www.vecarz.com" (titulo de Sketchfab): metadatos.py ahora limpia URLs,
  "(FREE)", "Rigged", "Blender" (probado con los 4 títulos sucios de modelos.json). Stills (6 modelos) + render (16) = 20 máquinas: la subida esperó 50 min en cola -> lanzar stills de <= 3 modelos mientras hay render.
- Stills 27-dic-2026 (revision-20261227-0218): E34 Stance LISTO (faro redondo real, BBS; calavera = paneles planos -> evitar faro_on,calavera_on,calavera + escenario estudio;
  probado plan.py con evitar de 3: 30/30 planes OK, gancho trasera). Siguen bloqueados: GT300 (rin con textura pixeleada -> falta rin_acabado), RWB (faro y calavera planos),
  Evo IX (faro con X amarilla, calavera de cuadros), M4 (faro gris/calavera blanca). R35 Tuning d31d50c7 -> "rechazado" (aro cian de caricatura, panel blanco interior).
  OJO edits.yml alterna a EXTERIOR si el último fue estudio y el modelo no trae "escenario": poner "escenario": "estudio" a los coches revisados solo en estudio.
  Stills de coches NUEVOS (busquedas/20261220-2045, sin probar): Senna Crxw wb, BMW e38 Cyberbody, E36 Street, Civic Type R '98 -> revisar_modelos 52044585220 (falta mirarlos y darlos de alta).
  No usar: 992 GT3 R (= 911, ya salió), Aventador SVJ Katana y Huracán Black-Panther (Aventador/Huracán ya salieron).
- Revisión 27-dic-2026 (mañana): 20261227-0659 (Evo X TA 8d23e1aa, edits.yml 52014520753) pasó verificar_edit pero NO se subió: gancho calavera_on y tomas calavera a pantalla completa con aro BLANCO plano
  alrededor de la mica, facetas low-poly y mica rosa. retocar.yml 52110013704 (0,15 -> trasera, 5 -> frente34, 11 -> rueda) pasó la verificación pero el push a renders fue RECHAZADO (revisar_modelos empujó
  a la vez) y se perdió. Arreglo: todos los workflows reintentan el push a renders con pull --rebase (probado con 2 clones), retocar.yml max-parallel 16 (tomaba los 20 runners) y remontar.yml acepta
  `retoque` (base edits.yml + tomas de retocar, fuera de la cola de renders): 20261227-1500-retoque -> SUBIDO https://youtube.com/shorts/y1mlo0EeME4 (JDM Legends #8, "usado": true).
  OJO: un edits.yml despachado a mano queda "pending" y el cron lo CANCELA (solo cabe 1 pendiente por grupo de concurrencia); rerun-failed-jobs de retocar también espera detrás del render.
- Coches 27-dic-2026: Civic Type R EK9 (b9604dd7) LISTO (girar, evitar faro_on/calavera_on/calavera; revision-20261227-1430). Nuevos con revisar_luces: Senna wb (llanta beige de textura, cola sin encuadre),
  E36 Street (rin cromo deformado, calavera salmón), E38 Cyberbody (logos Monster/Supreme). GT300: rin_acabado en rims_chromes arregla los rayos, el centro sigue pixeleado (19_-_Default es la llanta, no sirve) -> sigue bloqueado.
  "evitar" con rueda (faro_on,faro,rueda) hace fallar plan.py 30/30 (máx 4 por tipo): nunca evitar rueda.
  Listos tras el E34 (renderizando, edits.yml 52114869859): solo Civic EK9. Búsqueda nueva busquedas/20261227-1506.json (136 sin revisar); stills de Mustang GT Drift Spec 0312ea78,
  JDM style Drift Car 67613c6c y McLaren 720s LB 97ea6542 en revisar_modelos 52127588392 (FALTA mirarlos y darlos de alta). No usar E30 stance e622086e (E30 ya salió).
- Revisión 27-dic-2026 (noche): 20261227-2050 (BMW E34 Stance ffe1a3a1, edits.yml 52114869859, gancho frente34) pasó verificar_edit y revisión de cerca (BBS + calipers rojos, Pirelli, faros redondos)
  -> SUBIDO https://youtube.com/shorts/gpDONYdL7FU ("usado": true). Renderizando Civic EK9 (edits.yml 52149718092). Coches nuevos (revision-20261227-1627 / 20261228-0153 / -0206):
  LISTOS Supra MK4 Drift 67613c6c (evitar calavera_on/calavera: direccional ámbar encendida) y Mustang GT Drift 0312ea78 (luces en atlas LightA -> faro_calavera_tex 1.5 = calaveras rojas
  secuenciales; faro = lente cromado facetado -> evitar faro_on/faro); ambos probados plan.py 30/30. 720S LB 97ea6542 sigue con revisar_luces (OJO: en modelos TNR "RED_GLASS" puede ser
  un vidrio de VENTANA: mica_roja_on lo pintó de rojo; mirar x/z del dump antes de copiar mats de otro coche). Rechazados: 180SX itasha (personaje anime), S15 D-Lux, Corvette C8 Pandem.
- Revisión 28-dic-2026 (mañana): 20261228-1028 (Supra MK4 Drift 67613c6c) pasó todo -> SUBIDO https://youtube.com/shorts/yXYzE1wivR8 (JDM Legends #9, "usado": true). 20261228-0321 (Civic EK9 b9604dd7) falló
  "color" 0.044: coche blanco + rin gris + estudio negro con grade neutro = video B/N. Arreglo: montar.sh mide el color de las tomas y si sat < 0.10 usa el grade calido (remontar -> 20261228-1245: 0.159, OK).
  La toma cenital_gira del Civic se ve de juguete (techo blanco plano y vidrios negros planos) -> retocar.yml 52298099617 (6 -> frente34). Mustang Drift renderizando (edits.yml 52297180238, lanzado a mano: el cron de 06:17 no disparó).
  RWB 0e1f5e1c y GR Supra GT300 1666c351 -> "rechazado" (coche repetido: ya salieron 911 RWB y GR Supra). Stills de Challenger Demon off-road SDC (1.07M caras: pesado), Chaser widebody y 370Z RB Pandem (5k caras) en revisar_modelos.
  Stills 28-dic (revision-20261228-1348/-1456/-1616): rechazados Challenger off-road (orugas de juguete), Chaser wb y 370Z RB (low-poly), GT86 RB (paneles planos). Corvette C8 Anderson 29f02ae1 con
  revisar_luces (calaveras/faros = paneles blancos, coche negro oscuro). Audi RS5 LB f2bc62d0 LISTO: dump = atlas Lights1Mtl + mica RearLights1Mtl -> faro_calavera_tex 1.5 + mica_roja_on 0.2 = calavera roja
  real (antes salmón); evitar faro_on (plan.py 30/30). OJO filtrar caras antes de pedir stills: < 40k = low-poly de caricatura, > 800k = pedazos de render eternos.
  Mustang Drift (edits.yml 52297180238) tarda ~5.5 h (91 pedazos). El retoque del Civic (retocar 52298099617, pendiente detrás) lo CANCELA el cron de 18:17 si sigue pendiente:
  si salió cancelado, relanzar retocar.yml base_run 52149718092 cambios {"6": "frente34"} (el montaje ya usa el grade calido automático).
- Revisión 28-dic-2026 (noche): 20261228-1835 (Mustang GT Drift Spec 0312ea78) pasó todo -> SUBIDO https://youtube.com/shorts/QV77OqFIaV4 ("usado": true). 20261229-0103 (Audi RS5 LB f2bc62d0, edits.yml 52339639628)
  pasó verificar_edit pero NO se subió: close-ups "rueda" (tomas 1,5,13) = barril del rin como cilindro NARANJA plano con rayos negros hundidos (falso) -> retocar.yml 52434728069 (1->frente34, 5->perfil, 13->perfil; el 52430003623 falló en plan: 13->trasera quedaba junto a otra trasera, validar tomas vecinas ANTES de lanzar).
  Retoque Civic relanzado (retocar 52418918371). OJO: el cron de edits.yml dispara con HORAS de retraso (01:57 UTC) y CANCELA el retocar pendiente (pasó con el del Audi 52423016280):
  después de lanzar un retocar, revisar que no salió "cancelled" y relanzarlo (eso cancela el edits.yml pendiente, que sin coches listos iba a fallar igual).
  Stills revision-20261229-0158: Corvette C8 LB 9ceead2c (Ddiaz Design, TNR) muy real pero reveal por atrás (girar) y calaveras blancas -> dump: LightA atlas + red_glass (mica atrás, x+) -> mats como
  Aventador LB; C8 Anderson 29f02ae1 mismo esquema (TNR2) -> mismos mats + girar; stills de prueba en revisar_modelos 52429929434 (FALTA mirarlos y quitar revisar_luces). Rechazados Miata RB 396a7f52 (low-poly) y R35 RB 3e27164c (facetas).
- Revisión 29-dic-2026 (madrugada): 20261229-0236-retoque (Civic EK9 b9604dd7, retocar 52418918371, cenital -> frente34) pasó todo -> SUBIDO https://youtube.com/shorts/b5nCwfiqzi4 (JDM Legends #10, "usado": true).
  El título salió "Honda Civic Type R -98 ( Asset)" (titulo Sketchfab "-98 (Free Asset)"): metadatos.py ahora quita el paréntesis entero si trae free/asset/rigged... y "-98" -> "'98"
  (probado con los 59 títulos de modelos.json: ninguno vacío ni roto). El token no puede editar títulos ya subidos.
- Stills 29-dic-2026 (revision-20261229-0311): Corvette C8 LB 9ceead2c LISTO (girar + faro_calavera_tex LightA 1.5 + mica_roja_on red_glass 0.3 = chevrons LED rojos; evitar faro_on). C8 Anderson 29f02ae1:
  calaveras ya rojas pero sigue bloqueado (negro casi invisible + pieza blanca arrugada en la toma lateral, como 720S). Listos tras esto: Audi RS5 LB (retoque) y C8 LB -> faltan coches (meta >= 4).
  Lanzado edits.yml 52439251251 (C8 LB, pendiente detrás del retoque Audi 52434728069). Stills de candidatos nuevos (busquedas/20261227-1506): Urus SDC Carbone 647849f2, Teal Widebody Drift Coupe 31c0f68f,
  GT-R LB 2019 c13c252f en revisar_modelos 52439298290 (FALTA mirarlos y darlos de alta).
- Revisión 29-dic-2026 (mañana): 20261229-1030 (Corvette C8 LB 9ceead2c, edits.yml 52439251251) pasó verificar_edit y revisión de cerca (chevrons LED rojos, rin 5 rayos + Pirelli, rojo glossy) -> SUBIDO
  https://youtube.com/shorts/0KEGa1uCUMw ("usado": true). 20261229-0415-retoque (Audi RS5 LB f2bc62d0) NO se subió: el barril NARANJA plano del rin sale en TODAS las tomas (linea/perfil/frente34), no solo "rueda"
  -> retocar no sirve; Audi con revisar_luces. Dump: rin + llanta = UNA textura (Meshpart1Mtl) -> rin_acabado pintaría la llanta. Nuevo `mats.rin_tono` {mats, hue [0.02,0.12], sat_min, metal, rough}:
  solo los pixeles de ese tono se vuelven metal pulido (probado con bpy 4.2 en la sesión: zona naranja cambia, zona blanca igual). OJO: el código de blender_edit.py corre a nivel de MÓDULO:
  una variable "mx" pisó el bbox global (AttributeError 'ShaderNodeMix' has no 'x') -> en bloques nuevos usar SIEMPRE prefijo (_rt_*). Still del Audi con rin_tono: revisar_modelos 52532218667.
  E36 Street 13d0a12e LISTO (revision-20261229-1401: rin_acabado plata en BMWE36_felgen+wheel_19a, ojos de ángel; calavera salmón -> evitar calavera_on,calavera; plan.py 30/30, gancho faro_on);
  renderizando edits.yml 52537198784. Rechazados: Urus SDC (rin facetado), Teal drift (low-poly), GT-R LB 2019 c13c252f (faros paneles blancos), Tacoma Pikes Peak (logos de marcas). Con revisar_luces:
  GT-R R35 Aimgain dc1e3634 (calaveras blancas, llanta beige) y S15 LB 879d88a3 (stills NEGROS: coche no aparece, W=3.19 = piezas sueltas). Pocos coches listos: solo E36 (+ Audi si rin_tono sale bien).
  Audi con rin_tono (Meshpart1Mtl y luego + ChromeAndMetal2Mtl, revision-20261229-1422 / -1447): el barril SIGUE naranja mate -> no se sabe aún si el bloque no se aplica o si otro
  paso pisa el material después (p. ej. el de "chrome"); el print ahora es "DEBUGMAT RIN tono" para verlo en el log de revisar_modelos. Audi sigue con revisar_luces.
- Revisión 29-dic-2026 (noche): 20261229-1955 (BMW E36 Street 13d0a12e, edits.yml 52537198784) pasó verificar_edit pero NO se subió: gancho faro_on y tomas faro = ojos de ángel como
  donas blancas planas + mancha color piel dentro del faro; close-ups "rueda" = labio del rin facetado y llanta negra invisible. retocar.yml 52647998653: 0,15 -> frente34, 2,14 -> barrido,
  5 -> cenital, 7 -> linea, 11 -> perfil, 13 -> empuje (validado: sin nombres iguales seguidos ni 2 abiertas seguidas, máx 4 por tipo). edits.yml 52547841069/52602439908/52639239511
  fallaron "no quedan coches MODIFICADOS sin usar" (solo E36 listo). Stills: Audi rin_tono con log DEBUGMAT + GT-R LB be709498, Anglia rally 09ab93d8, AZ-1 LBWK 74ace74e (revisar_modelos 52648337254);
  dump GT-R Aimgain (52648403151).
- Coches 30-dic-2026: Audi RS5 LB: el barril naranja NO estaba en ninguna textura (DEBUGMAT pix: 0-0.3% de pixeles naranjas): es la PINTURA (Paint1Mtl, malla de la carrocería)
  -> rin_tono no servía; nuevo mats.barril_pintura (caras de pintura dentro del cilindro de cada rueda -> metal; probado con bpy 5.1 sintético). GT-R Aimgain: llanta beige manchada =
  brake dust (polvo_rin 0.7) sobre un material "Wheel1A" que trae rin+llanta -> mats.polvo_rin 0.08; con girar + faro_calavera_tex las calaveras salen aros rojos reales.
  rin_acabado/rin_tono: "Material" agarraba también Material.001..006 (split ".0") -> "=Nombre" = material exacto. Anglia rally 09ab93d8 nuevo (muy real; mats de luces y rin en prueba).
  Rechazados GT-R LB be709498 (pintura lila arcilla) y AZ-1 LBWK 74ace74e (logos reales, luces planas). FETCH_HEAD cambia con cada pull: leer renders con origin/renders.
- Revisión 30-dic-2026 (madrugada): 20261230-0403-retoque (BMW E36 Street, retocar 52647998653, gancho frente34) pasó verificar_edit y revisión de cerca -> SUBIDO https://youtube.com/shorts/PP5dsBOeKdY ("usado": true).
  GT-R Aimgain dc1e3634 LISTO, renderizando edits.yml 52677055297 (el 52676654148 falló "no quedan coches": tenía "aprobado": false (el plan exige modificado + APROBADO + sin revisar_luces) -> al desbloquear un coche poner también "aprobado": true). Pendiente: Audi (still diag BARRIL en revisar_modelos, mirar log) y Anglia (calavera tapada, rin negro). Solo 1 coche listo: faltan >= 3.
- Revisión 30-dic-2026 (mañana): 20261230-1002 (GT-R Aimgain dc1e3634, edits.yml 52677055297) NO se subió: falló verificar_edit (frames negros 84-89 = toma 3 "rueda" del lado -Y, rin negro invisible;
  la "rueda" der sí se ve). Causa: la rueda del lado +Y la dibuja TiraIzq (420, adelante) y la del -Y solo tenía RellenoRueda 150 desde arriba (rin glossy negro = solo reflejos).
  Arreglo: rueda sin lado usa un espejo de TiraIzq en -Y (still revision-20261230-1312: rayos ya visibles, antes negro). retocar.yml 52752188780 re-renderiza la toma 3 con el arreglo.
  Audi RS5 LB: no trae ruedas separadas (RUEDAS=[]) y barril_pintura no hacía nada -> ahora usa "mats_rueda" (Meshpart1Mtl): BARRIL 398 caras, pero el barril SIGUE naranja mate
  (no es Paint1Mtl ni textura detectada) -> sigue con revisar_luces. revisar_modelos con variantes=dump fallaba en guardar (sin jpg = commit vacío): ahora sale OK.
  -> 20261230-1401-retoque (retocar 52752188780) pasó verificar_edit y revisión de cerca -> SUBIDO https://youtube.com/shorts/WASD5GCtZVE (JDM Legends #11, "usado": true). Ya NO queda ningún coche listo.
  Anglia 09ab93d8 (revision-20261230-1448): rin_acabado en Tire_real_Material.072 (dump: 8 objs, color 0 + tex) tampoco pinta el rin -> sigue agujero negro; el rin no es
  "Material" ni ".072" (probar .071 o DIAG_LLANTAS). Sigue con revisar_luces. Faltan coches listos: 0 (buscar_modelos / desbloquear 720S, C8 Anderson, Senna, E38).
- Revisión 30-dic-2026 (noche): sin edits nuevos (edits.yml falló 3 veces "no quedan coches"). DIAG: revisar_modelos.yml con variantes=diag activa DIAG_LLANTAS y ahora lista también
  piezas que CRUZAN la rueda (rines de 2 ruedas en un objeto). Anglia: Tire_real_* es la llanta del PACK; los rines son Object_76 'Material' (+Y) y Object_77 'Material.001' (-Y, el que ve la toma
  rueda). Con rin_acabado en ambos (metal y luego pintado) el rin SIGUE negro: no le llega luz (causa sin encontrar: ni pasarruedas ni llanta vieja) -> sigue con revisar_luces.
  buscar_modelos (busquedas/20261231-0043.json: restomod, hot rod, rally, dtm, super gt...). Stills (revision-20261231-0156/-0200/-0254/-0316): Polestar 1 Drift b59764e4 LISTO (girar +
  faro_calavera_tex en atlas lightsbasekspolestarngr_* + calavera left_rear_light_002 + polvo_rin 0.08 + rin_acabado "=wheel_1" negro = costado de llanta que salía blanco) -> edits.yml 52892751612.
  Rechazados: M5 F90 (facetas blancas), Allerauto Wolf (low-poly), Puma Rally1 y M4 DTM (logos Red Bull/Castrol/Puma), GR Yaris WRC e i20 WRC vecarz (cámara/escala rotas + logos), Beck F132 (sin texturas).
  Con revisar_luces: Hot Rod Pickup 7b882dc2 (rat rod muy real con girar, pero vidrios = lámina arrugada; falta dump del vidrio) y Hot Rod roadster 2e36cc55 (panel blanco, faro plano). Vecarz rally = cámara rota: no pedir más.
  Un still con 5 tomas tarda 45-90 min; si un modelo se atora, cancelar el run (guardar tiene if: always() y sube los demás).
- Revisión 31-dic-2026 (mañana): 20261231-0802 (Volvo Polestar 1 Drift b59764e4, edits.yml 52892751612) pasó verificar_edit y revisión de cerca (calaveras LED rojas, faro LED, rin 5 rayos con remaches)
  -> SUBIDO https://youtube.com/shorts/4FTC-0Ru2Og ("usado": true). Quedaban 0 coches listos -> stills de 8 candidatos (revision-20261231-1403, dump en revisar_modelos 52966751089):
  en prueba con girar WRX STI Varis 004ff32b, McLaren 650S GT3 e3e3452c y M3 GTR E46 NFSMW 7deca432 (faro_calavera "light" + mica "lglass"); rechazados 720S GT3 y BRZ GT300 (logos de patrocinadores),
  Charger Hellcat (de serie, llanta de mármol), Gemera LB (paneles blancos), M4 GT3 G82 (negro invisible + piezas blancas). En esta sesión `git fetch origin renders` NO mueve origin/renders:
  usar `git fetch origin +renders:refs/remotes/origin/renders`.
  Stills con girar (revision-20261231-1534): WRX STI Varis 004ff32b y 650S GT3 e3e3452c LISTOS (calavera LED roja, reveal de frente; faro_on oscuro -> evitar faro_on). Renderizando 650S GT3
  (edits.yml 52992112066). M3 GTR E46: el pedazo del still murió (runner perdido, log 404) -> relanzado revisar_modelos (calavera_on,faro_on,reveal34,trasera): FALTA mirarlo y quitar revisar_luces.
- Revisión 1-ene-2027 (madrugada, 31-dic MX): 20261231-2126 (McLaren 650S GT3 e3e3452c, edits.yml 52992112066) pasó verificar_edit pero NO se subió: toma 6 "cenital_gira" = disco blanco quemado plano
  (reflejo redondo) sobre el parabrisas/cabina. Resto real (calaveras LED rojas, rin 10 rayos + caliper rojo, Michelin). retocar.yml 53063817731 (6 -> perfil), en cola detrás del render del WRX
  (edits.yml 53028914033). M3 GTR E46 7deca432 (revision-20261231-1637): calavera salmón plana y faro blanco plano -> sigue con revisar_luces. Listos después del WRX y el 650S: 0 ->
  stills de Cefiro A31 539b2257, Skyline R33 6df98cc4 y 180sx b37cea6e en revisar_modelos 53063990508 (FALTA mirarlos; ver si vienen modificados).
- Revisión 1-ene-2027 (mañana): 20270101-0448-retoque (McLaren 650S GT3, cenital -> perfil) pasó todo -> SUBIDO https://youtube.com/shorts/iYuwa2sozmU ("usado": true, también el 650S LB 22de601a = mismo coche).
  edits.yml 53028914033 (WRX) falló en montar: download-artifact de las 90 tomas murió por ECONNRESET (transitorio) -> rerun-failed-jobs = 20270101-1244. Arreglo: las descargas "toma-*" de edits/retocar/remontar
  tienen id + continue-on-error y una 2a descarga tras 30 s si falló (actionlint OK). 20270101-1244 pasó verificar_edit pero NO se subió: close-ups rueda = labio del rin facetado + etiqueta blanca -> retocar 53140503171
  (1,15 -> linea, 7 -> calavera). Stills revision-20270101-0125/-1348: Cefiro A31 539b2257 (girar; calca Volk en espejo en rueda) y Skyline R33 6df98cc4 (llanta = hueco negro: no se cambia por la del pack) con revisar_luces;
  180SX livery b37cea6e rechazado (logos HKS/Work, calavera salmón). Tras el WRX quedan 0 coches listos: arreglar llanta del R33 (Object_4 'Scene_-_Root') o buscar más.
  20270101-1427-retoque (WRX, retocar 53140503171) pasó verificar_edit pero NO se subió: la calavera nueva (toma 7, vista de lado) enseña el interior como panel BLANCO plano -> retocar 53152076952
  (base 53028914033: 1,15 -> linea, 7 -> faro; validado sin nombres iguales seguidos, máx 4 por tipo). Lo revisa/sube la siguiente corrida (carpeta *-retoque nueva).
- Revisión 2-ene-2027 (1-ene noche MX): 20270101-1610-retoque (WRX STI Varis 004ff32b, retocar 53152076952) pasó verificar_edit y revisión de cerca (calaveras LED rojas, faros ahumados, reveal real) -> SUBIDO
  https://youtube.com/shorts/PifDfVNcSvg (JDM Legends #12, "usado": true). Quedan 0 coches listos (edits.yml falla "no quedan coches"). R33 6df98cc4: el coche se apoyaba en los RINES (objetos tire33, material gray.001)
  y la llanta real (Object_4 'Scene_-_Root', sin "tire") quedaba 9 cm bajo el piso sin cambiarse por la del pack -> nuevo mats.llanta / mats.no_llanta (nombres exactos; probado con bpy 5.3 sintético: R33 toma
  Object_4 y deja fuera tire33, WRX igual que antes). Still R33 + dump Cefiro (calca Volk en espejo) en revisar_modelos (FALTA mirarlos).
  Stills revision-20270102-0126/-0128: R33 con mats.llanta = Pirelli + rin visible, apoyado bien -> LISTO; Cefiro con nuevo mats.ocultar (Material_25 = calca Volk en espejo; piezas con TODOS sus materiales
  en la lista se esconden, probado con bpy sintético) -> LISTO. Lanzado edits.yml. Stills de Silvia S13 bagged 6fa8f194 y Rachel's 350z NFS U2 3f31920c en revisar_modelos 53225509130 (FALTA mirarlos).
- Revisión 2-ene-2027 (mañana): 20270102-0753 (Nissan Cefiro A31 539b2257, edits.yml 53229889161) pasó verificar_edit y revisión de cerca (TE37 + Pirelli, blanco glossy, calavera roja) -> SUBIDO
  https://youtube.com/shorts/yXH-XAgwxeU (JDM Legends #13, "usado": true). Stills revision-20270102-0144: Silvia S13 bagged 6fa8f194 y 350Z NFS 3f31920c -> "rechazado" (low-poly/facetas).
  Lanzado edits.yml con el R33 6df98cc4 (último coche listo) y buscar_modelos con 30 consultas nuevas (rwb, s2000, gr86, jzx100, lfa...): FALTA revisar sus stills y dar de alta >= 4 coches.
  Stills revision-20270102-1413 (de esa búsqueda, busquedas/20270102-1244.json): BMW M2 Widebody Drift a5e6243a (disco de freno lila brillante, calavera de plástico blanco) y Nissan Z VeilSide ea6b43a3
  (negro casi invisible, alerón con texto VeilSide repetido) con revisar_luces; LFA VX Custom 6dd7a297 rechazado (plástico naranja, paneles blancos). Sin coches listos tras el R33: siguen candidatos
  240SX all bodykit 9c78e89e y Silvia S15 Custom 4455420f: stills en revisar_modelos 53309060805 (FALTA mirarlos) (no usar: RWB 993 = 911, Mustang RTR = Mustang, Camaro NASCAR = Camaro).
