from rest_framework import serializers
from .models import *

class CitizenSerializer(serializers.ModelSerializer):
    class Meta:
        model = Citizen
        fields = '__all__'


class SchemesSerializer(serializers.ModelSerializer):
    class Meta:
        model = Schemes
        fields = '__all__'