from rest_framework import serializers
from accounts.models import User


class UserRegistrationSerializer(serializers.ModelSerializer):
    """Serializer for user registration"""
    password = serializers.CharField(
        write_only=True,
        min_length=6,
        style={'input_type': 'password'}
    )
    password_confirm = serializers.CharField(
        write_only=True,
        min_length=6,
        style={'input_type': 'password'}
    )
    
    class Meta:
        model = User
        fields = [
            'email',
            'username',
            'name',
            'password',
            'password_confirm',
            'role',
            'department',
            'enrollment_id'
        ]
        extra_kwargs = {
            'email': {'required': True},
            'username': {'required': True},
            'name': {'required': True},
            'role': {'required': True},
            'department': {'required': False, 'allow_blank': True},
            'enrollment_id': {'required': False, 'allow_blank': True},
        }
    
    def validate_role(self, value):
        """Validate role is student or staff"""
        if value not in ['student', 'staff']:
            raise serializers.ValidationError('Role must be either "student" or "staff"')
        return value
    
    def validate(self, attrs):
        """Validate password match"""
        password = attrs.get('password')
        password_confirm = attrs.get('password_confirm')
        
        if password != password_confirm:
            raise serializers.ValidationError({
                'password_confirm': 'Passwords do not match'
            })
        
        return attrs
    
    def create(self, validated_data):
        """Create user with hashed password"""
        validated_data.pop('password_confirm')
        password = validated_data.pop('password')
        
        user = User.objects.create_user(
            email=validated_data['email'],
            username=validated_data['username'],
            name=validated_data['name'],
            password=password,
            role=validated_data.get('role', 'student'),
            department=validated_data.get('department', ''),
            enrollment_id=validated_data.get('enrollment_id', '')
        )
        return user


class UserProfileSerializer(serializers.ModelSerializer):
    """Serializer for user profile"""
    class Meta:
        model = User
        fields = ['id', 'email', 'username', 'name', 'role', 'department', 'enrollment_id', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at', 'email', 'role']


class UserDetailSerializer(serializers.ModelSerializer):
    """Serializer for detailed user information"""
    class Meta:
        model = User
        fields = ['id', 'email', 'name', 'role', 'department', 'enrollment_id', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']
