from rest_framework import serializers
from tienda.models import *

class TblKardexSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblKardex
        fields = '__all__'

class TblProductoSerializer(serializers.ModelSerializer):
    tblkardex = TblKardexSerializer(read_only=True)  # nombre del atributo reverse

    class Meta:
        model = TblProducto
        fields = '__all__'

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Compatibilidad con la app móvil. En la BD, prod_tipo pasó a llamarse prod_grupo y prod_codigo a prod_tipo.
        # Las claves ANTIGUAS conservan su contenido anterior:
        #   prod_tipo   = MOTOCICLETA / ACCESORIO          (ahora prod_grupo)
        #   prod_codigo = MOTOCICLETA / CASCO / GUANTE...  (ahora prod_tipo)
        # Las nuevas (prod_grupo, prod_codigo_interno) se suman. Retirar las antiguas cuando la app esté actualizada.
        data['prod_codigo'] = data['prod_tipo']
        data['prod_tipo'] = data['prod_grupo']
        # prod_nombre y prod_porcenta_dcto dejaron de ser columnas; se mantienen las claves para la app:
        # el nombre es TIPO MARCA MODELO y el descuento por producto ya no existe (siempre 0).
        data['prod_nombre'] = instance.prod_nombre
        data['prod_porcenta_dcto'] = '0.00'
        # prod_tono tampoco existe ya (el color es una variante del producto); la clave se mantiene vacía
        data['prod_tono'] = None
        # La foto principal vive ahora en MySQL (tbl_imagen). `prod_imagen` conserva el nombre del archivo antiguo; los productos
        # nuevos ya no tienen ese archivo, así que la app debe usar esta ruta (relativa al host de la API): /catalogo/producto/<id>/imagen/
        data['imagen_url'] = instance.url_imagen
        # Ficha del accesorio resumida (solo quedan tipo, certificación y material): las demás columnas se eliminaron
        for columna in ('prod_visor', 'prod_calota_externa', 'prod_calota_interna', 'prod_ventilacion', 'prod_almohadilla',
                        'prod_hebilla', 'prod_proteccion', 'prod_cierre', 'prod_medidas'):
            data[columna] = None
        return data


class TblClienteSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblCliente
        fields = '__all__'

class TblVentaSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblVenta
        fields = '__all__'

class TblUsuarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblUsuario
        fields = '__all__'

class TblDetVentaSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblDetVenta
        fields = '__all__'

class TblMetodoPagoSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMetodoPago
        fields = '__all__'