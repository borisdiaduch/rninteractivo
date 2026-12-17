# Rendimiento de notas (Marfeel) — Diario RÍO NEGRO

Tablero con páginas vistas por día, autores con más lecturas, origen del tráfico y la
lista de notas con buscador. Se publica en
https://borisdiaduch.github.io/rninteractivo/rnmarfeel/ y no aparece en buscadores (noindex).

## Cómo se actualiza

GitHub Actions (`.github/workflows/marfeel.yml`) corre cada 15 minutos (05, 20, 35 y 50; GitHub
puede demorar unos minutos los horarios programados) y trae los últimos 90 días: totales por día,
autores, origen del tráfico y las 1000 notas más leídas con su serie diaria (unos 7 minutos, porque
la API de Marfeel permite 1 consulta por minuto para toda la cuenta).

Una vez por día, en la primera corrida después de las 4, también arma el **archivo**: todas las notas
con lecturas en el período, solo con totales, para el buscador (una consulta por cada 500 notas).

Los datos se publican **cifrados** en la rama `marfeel-datos` (un único commit que se reemplaza en
cada corrida, para no engordar el repo) y la página los baja de ahí. En main no hay datos.
Se puede correr a mano desde Actions → «Tablero Marfeel» → «Run workflow» (con la opción de
rearmar el archivo).

## Puesta en marcha (una sola vez)

En el repo: Settings → Secrets and variables → Actions → New repository secret:

- `MARFEEL_EMAIL`: el email del usuario de API de Marfeel
- `MARFEEL_PASSWORD`: su contraseña

- `MARFEEL_USUARIOS`: quiénes pueden ver el tablero, una línea `usuario:contraseña` por persona

Los datos se publican cifrados: la página pide usuario y contraseña y los descifra en el navegador.
Sin `MARFEEL_USUARIOS` no se publica ningún dato. Para sumar o quitar a alguien, editar ese secreto
y correr la acción a mano; las contraseñas conviene que sean largas (12 caracteres o más) y no obvias.

Hasta que estén cargados, la acción no hace nada y el tablero dice «Sin datos todavía».

## Qué pedirle a quien administra Marfeel en el diario

1. Crear un usuario con un email genérico (no personal).
2. Activarle el **rol de API**.
3. Si la cuenta entra con SSO, ponerle a ese usuario una contraseña propia con «Forgot your
   password» en el login de Compass (los usuarios Admin no sirven para la API con SSO).
4. Pasar email y contraseña por un canal privado.
5. En Explore, armar un reporte agrupado por URL, Title, Author y Section, tocar
   **Get JSON API** y pasar el texto que copia (para confirmar los nombres internos).

El token no se pide: el script lo genera con ese usuario en cada actualización.

## Ajustes

`ajustes.json`: cantidad de días y nombres internos de las dimensiones de autor, sección y
medio de llegada. Si la acción falla con un error que menciona una dimensión, copiar acá el
nombre que aparece en `groupBy` del JSON de «Get JSON API».

## Probarlo en una computadora

Copiar `config.ejemplo.json` como `config.json` (no se sube: está en .gitignore), completar
email y contraseña y correr `python3 rnmarfeel/actualizar.py`. Con `--demo` arma datos de ejemplo
rotulados (no subir ese resultado).
