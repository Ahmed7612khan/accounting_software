from rest_framework import serializers


from .models import *


class SelfAcoountsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Accounts
        fields = "__all__"
    

 
class AccountsSerializer(serializers.ModelSerializer):
    self_account = SelfAcoountsSerializer(many=True, read_only=True)
    class Meta:
        model = Accounts
        fields = "__all__"

class OpenAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = OpenAccount
        fields = "__all__"