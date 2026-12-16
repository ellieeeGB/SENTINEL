from sentinel.almacenamiento.base_datos.analitica import AnaliticaMixin
from sentinel.almacenamiento.base_datos.calidad_datos import CalidadDatosMixin
from sentinel.almacenamiento.base_datos.ciclos import CiclosMixin
from sentinel.almacenamiento.base_datos.comentarios import ComentariosMixin
from sentinel.almacenamiento.base_datos.conexion import ConexionMixin
from sentinel.almacenamiento.base_datos.eventos import EventosMixin
from sentinel.almacenamiento.base_datos.imagenes import ImagenesMixin
from sentinel.almacenamiento.base_datos.interacciones import InteraccionesMixin
from sentinel.almacenamiento.base_datos.paginas import PaginasMixin
from sentinel.almacenamiento.base_datos.publicaciones import PublicacionesMixin
from sentinel.almacenamiento.base_datos.staging import StagingMixin
from sentinel.configuracion.ajustes import Settings


class AnalyticsDB(
    ConexionMixin,
    PaginasMixin,
    PublicacionesMixin,
    ComentariosMixin,
    ImagenesMixin,
    InteraccionesMixin,
    CalidadDatosMixin,
    AnaliticaMixin,
    EventosMixin,
    CiclosMixin,
    StagingMixin,
):
    pass


def get_analytics_db(settings: Settings) -> AnalyticsDB:
    return AnalyticsDB(settings)
