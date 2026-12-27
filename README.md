# Controller · candidato de laboratorio

Biblioteca Python para coordinar destinos explícitos y autorizados. Fleet.call
ensaya rfid_plan y rfid_apply con referencias sintéticas. El host decide
la identidad, los destinos, la autorización y la aprobación de cada plan.
CSMS conserva la política local y las comprobaciones de seguridad.

VersionRemote es cliente MCP de lectura. Solo admite la consulta de versión
del cargador registrado. La versión por sí sola devuelve unsupported.
No hay proveedor publicado, escritura real ni recuperación de aprobaciones.
Los destinos de pruebas son ficticios y el servidor de prueba vive en memoria.

## Validación local con Python 3.12

Desde la raíz, con la biblioteca estándar, ejecutar

```sh
python3 -B -m unittest discover -s tests -v
```

Con el SDK de Python mcp==1.29.0 ya instalado en un entorno aislado, ejecutar

```sh
python3 -B -m fleet_mcp_smoke
```

Ambas pruebas son locales y no necesitan acceso a equipos ni credenciales.
El SDK es opcional y se distribuye por separado. No usar en producción.

## Licencias

LICENSE aplica a las contribuciones propias de Controller. El ensayo opcional
importa el SDK modelcontextprotocol/python-sdk (mcp 1.29.0), distribuido por
separado. MCP-LICENSE.txt reproduce íntegramente su licencia y atribución.
El paquete no incorpora fuentes del SDK ni de sus dependencias.
