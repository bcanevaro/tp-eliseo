## Why

Las expensas son lo que más preguntan los vecinos y el agente Gastos ya las responde, pero los datos que usa (liquidaciones, facturas y cuentas corrientes) solo entran a la base desde los `plataforma.json` de la demo. Desde el panel no se ven ni se cargan: la administración no puede revisar qué le contesta el bot, un edificio nuevo nunca tiene expensas (y Gastos no le sirve) y los pagos de los vecinos no se registran en ningún lado.

## What Changes

- **Sección "Expensas" del edificio** (`/expensas`, en las píldoras del edificio junto a Vecinos y Comunicados):
  - **Liquidación emitida:** total, variación con el mes anterior, vencimiento y deuda del edificio; los gastos con su rubro, su factura y su monto; el peso de cada rubro; y las cuentas por unidad (lo que se le cargó en el período y su saldo de hoy).
  - **Liquidación en preparación (borrador):** la administración la abre para el período que toca, agrega gastos (con proveedor y fecha de factura, o sin factura) o los quita, ve cómo se repartiría entre las unidades y la **emite** con fecha de emisión y vencimiento, o la descarta. El borrador arranca con los gastos fijos sin factura de la última liquidación (sueldo del encargado, fondo de reserva).
- **Emitir** deja la liquidación fija, el bot empieza a verla y a cada unidad se le carga su parte en la cuenta corriente. La parte sale del motor de reglas (`motor.prorratear`), nunca de un LLM.
- **Cuenta corriente de cada unidad** (`/expensas/unidades/<id>`): movimientos con el saldo acumulado y un formulario para registrar pagos.
- **El bot solo ve lo emitido:** `lectura.periodos_liquidados` y `lectura.liquidacion` filtran por estado.
- Base: la columna `estado` en `liquidaciones` (`'emitida'` por defecto, así las bases existentes no cambian de comportamiento).

## Capabilities

### New Capabilities

- `expensas-panel`: preparación, emisión y consulta de liquidaciones de expensas y cuentas corrientes desde el panel.

### Modified Capabilities

- `agente-gastos` (`openspec/changes/agente-gastos`): las tools leen solo liquidaciones emitidas. Sin cambios en el agente.

## Impact

- **Dueño:** Bautista.
- **Depende de:** `agente-gastos` (motor de reglas y lectura), `cuentas-administracion` (aislamiento por administración) y el panel web (`docs/specs/panel-web.md`, sección 4.15), cuyas reglas de componentes, estilos y textos sigue la sección nueva. No agrega componentes.
- **Código:** `eliseo/expensas.py` (dominio), `eliseo/panel/expensas.py` (servicio con sesión), `eliseo/web/expensas.py` y `eliseo/web/rutas/expensas.py` (presentación y rutas), dos páginas y un parcial, `plataforma/db.py` (columna y migración), `plataforma/lectura.py` (filtro) y `scripts/seed_db.py` (INSERT con columnas).
- **Fuera de alcance:** subir el PDF de una factura, intereses por mora, expensas extraordinarias separadas de las ordinarias y el aviso automático a los vecinos al emitir (se puede mandar un comunicado).
