from pydantic import BaseModel
from typing import List, Optional


class ProjectRequirements(BaseModel):

    project_name: str

    project_category: str

    project_type: str

    business_objective: str

    target_users: List[str]

    deployment_type: str

    architecture_style: str

    frontend_stack: List[str]

    backend_stack: List[str]

    ai_stack: List[str]

    infrastructure_stack: List[str]

    database_stack: List[str]

    integrations: List[str]

    authentication_requirements: List[str]

    authorization_requirements: List[str]

    compliance_requirements: List[str]

    scalability_requirements: List[str]

    monitoring_requirements: List[str]

    ci_cd_requirements: List[str]

    notification_requirements: List[str]

    analytics_requirements: List[str]
    
    core_features: List[str]

    core_modules: List[str]

    ai_capabilities: List[str]

    workflow_automations: List[str]
    
    security_requirements: List[str]

    github_requirements: List[str]

    reporting_requirements: List[str]

    performance_tracking_requirements: List[str]

    project_constraints: List[str]

    estimated_scale: str

    estimated_team_size: str

    estimated_timeline: str

    future_expansion_goals: List[str]