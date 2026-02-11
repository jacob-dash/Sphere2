from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Agent


class MultiSelectField(forms.CharField):
    """Custom field that handles comma-separated values as multiple selections"""
    def __init__(self, choices, *args, **kwargs):
        self.choices_list = choices
        super().__init__(*args, **kwargs)
    
    def to_python(self, value):
        if not value:
            return ""
        if isinstance(value, str):
            return value
        # If it's a list, join with comma
        if isinstance(value, (list, tuple)):
            return ",".join(value)
        return str(value)


class MultiSelectWidget(forms.CheckboxSelectMultiple):
    """Widget that stores selected values as comma-separated string"""
    def value_from_datadict(self, data, files, name):
        # Return as list for MultipleChoiceField processing
        return data.getlist(name)
    
    def value_omitted_from_data(self, data, files, name):
        return name not in data


class SignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "password1", "password2")


class AgentForm(forms.ModelForm):
    agent_timezones = forms.MultipleChoiceField(
        choices=Agent.TIMEZONE_CHOICES,
        widget=MultiSelectWidget(),
        required=False,
    )
    
    class Meta:
        model = Agent
        fields = (
            "name",
            "handler_user",
            "assigned_agent_group",
            "agent_timezones",
            "relay_identifier",
            "discord_name",
            "notes",
            "relay_status",
            "status",
        )
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 4, "placeholder": "Add notes about this agent..."}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Populate the agent_timezones field with existing values
        if self.instance and self.instance.pk and self.instance.agent_timezones:
            self.fields['agent_timezones'].initial = self.instance.agent_timezones.split(',')
    
    def clean_agent_timezones(self):
        data = self.cleaned_data.get('agent_timezones')
        if isinstance(data, list):
            return ",".join(data)
        return data or ""
    
    def save(self, commit=True):
        instance = super().save(commit=False)
        # Ensure agent_timezones is stored as comma-separated string
        tz_data = self.cleaned_data.get('agent_timezones')
        if isinstance(tz_data, list):
            instance.agent_timezones = ",".join(tz_data)
        else:
            instance.agent_timezones = tz_data or ""
        if commit:
            instance.save()
        return instance
