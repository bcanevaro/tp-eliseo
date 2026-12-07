## ADDED Requirements

### Requirement: Queja contra la administración canalizada a una persona
Si el intake devuelve `QUEJA_ADMINISTRACION` (como intent principal o en `multi`), el workflow SHALL responder sin discutir, sin defender a la administración y sin asignar culpas, reconociendo el malestar del vecino, y SHALL abrir un pedido de hablar con la administración con el texto de la queja y la charla reciente, igual que el botón "Hablar con la administración". La rama no usa LLM ni la repregunta de UNKNOWN.

#### Scenario: Queja sin pedido abierto
- **WHEN** el vecino del 4°B, sin pedidos de hablar abiertos, escribe "La administradora es una inútil, hace un mes que nadie me contesta"
- **THEN** el bot responde reconociendo su malestar y que le pasó el mensaje a la administración para que le escriba una persona, sin repreguntar, y en la bandeja aparece un pedido de hablar con la administración con ese texto

#### Scenario: Queja y reclamo en el mismo mensaje
- **WHEN** el vecino escribe "La administración no hace nada y se me llueve el baño"
- **THEN** el reclamo sigue su rama (pide el dato que falta) y, por separado, la queja abre el pedido de hablar con la administración

### Requirement: Una queja no duplica el pedido abierto
Si el vecino ya tiene un pedido de hablar con la administración abierto, una queja SHALL NOT abrir otro: el bot SHALL decirle que la administración ya tiene su pedido, y la queja SHALL quedar en el chat de ese pedido.

#### Scenario: Queja con un pedido abierto
- **WHEN** el vecino ya tiene un pedido de hablar con la administración sin responder y escribe "¿Nadie piensa contestarme? Son un desastre"
- **THEN** no se abre un segundo pedido, el bot le dice que la administración ya tiene su pedido y la queja queda en el chat de ese pedido
