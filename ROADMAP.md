# Hoja de ruta · Roadmap

OpenUHI quiere que cualquier ciudad pueda ver dónde se calienta más y por qué. Cada pilar tiene
issues pequeños y listos para tomar: comenta en uno y espera a que te lo asignemos
([claim-first](CONTRIBUTING.md#reglas-para-tomar-un-issue)).

*OpenUHI aims to let any city see where it runs hotter and why. Pick an issue, comment, and wait to
be assigned.*

| Hito · Milestone | Qué incluye · Scope |
|---|---|
| [v0.2.0](https://github.com/Joaquincuevas/openuhi/milestone/3) | Publicar en PyPI, CLI más amable, más tests |
| [Fase 2 — Latinoamérica](https://github.com/Joaquincuevas/openuhi/milestone/1) | Ciudades LatAm, conectores de estaciones, docs en ES/PT |
| [Fase 3 — Global](https://github.com/Joaquincuevas/openuhi/milestone/2) | Monitoreo periódico, galería automática, nuevas fuentes |

## 1. Ciudades · Cities

Una ciudad nueva es un archivo YAML. Guía: [Add your city](https://joaquincuevas.github.io/openuhi/add-city/).

- 🇵🇪 #1 Lima · 🇦🇷 #2 Buenos Aires · #55 Rosario · #56 Córdoba
- 🇲🇽 #3 Ciudad de México · #10 Guadalajara · #59 Monterrey
- 🇨🇴 #4 Bogotá · #7 Medellín · #54 Cali
- 🇧🇷 #5 São Paulo · #57 Rio de Janeiro · #58 Belo Horizonte
- 🇺🇾 #6 Montevideo · 🇵🇾 #60 Asunción · 🇵🇦 #61 Ciudad de Panamá
- 🇪🇨 #52 Quito · #53 Guayaquil
- 🇨🇱 #8 Antofagasta · #9 Temuco
- Herramientas: #20 validar YAML en CI · #21 `openuhi new-city`

¿Tu ciudad no está? Abre un issue con la plantilla **Nueva ciudad**.

## 2. Estaciones y validación · Stations and validation

La temperatura superficial no es temperatura del aire. Los conectores traen datos de estaciones
locales para comparar.

- Conectores: #11 SINCA (CL) · #13 SMN (AR) · #14 SENAMHI (PE) · #15 INMET (BR) · #67 IDEAM (CO) · #68 SMN/CONAGUA (MX) · #69 INAMHI (EC)
- Datos: #12 verificar códigos DMC
- Ciencia: #29 validación LST vs aire

## 3. Calidad y experiencia · Quality and experience

- 🐣 Primeros PRs (first-timers-only): #47 `--version` · #48 `openuhi cities` con país · #49 ayuda del CLI en inglés · #50 `.editorconfig` · #51 `py.typed`
- Tests: #62 `satellite.py` · #63 `pipeline.run` · #64 conector DMC
- Infra: #32 imagen Docker
- Docs: #65 glosario · #66 guía de ciudades en ES/PT · #17 CONTRIBUTING en EN/PT

## 4. Monitoreo global · Global monitoring

- #25 galería interactiva · #26 series temporales · #27 matriz de jobs por ciudad
- #28 backend Google Earth Engine · #30 isla de calor nocturna · #31 población expuesta

---

¿Ideas? Abre un issue o escribe en Discussions. *Ideas welcome in issues or Discussions.*
