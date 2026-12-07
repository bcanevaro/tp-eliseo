## ADDED Requirements

### Requirement: Seguimiento en la página del caso
La página del caso SHALL mostrar, además del reclamo, el grupo, el dictamen y la decisión, el plan para solucionarlo (checklist), los mensajes a los involucrados con su historial y el cierre manual (spec `seguimiento`). Con el caso decidido, el plan y los mensajes SHALL ir antes que el dictamen. Un caso aprobado SHALL mostrarse "Aprobado · en curso", y la pestaña del historial de casos, "En curso". Al decidir por HTMX, el seguimiento y el cierre SHALL aparecer sin recargar la página.

#### Scenario: Después de aprobar
- **WHEN** la administración confirma la aprobación
- **THEN** la página muestra "Aprobado · en curso", el plan, el formulario de mensajes y "Cerrar el caso"
