from django.db import migrations

class Migration(migrations.Migration):
    dependencies=[("identity","0004_management")]
    operations=[migrations.RunSQL("""
    ALTER TABLE identity_managementgrant ADD CONSTRAINT grant_branch_pair
    FOREIGN KEY(tenant_id,branch_id) REFERENCES tenancy_branch(tenant_id,id);
    ""","ALTER TABLE identity_managementgrant DROP CONSTRAINT grant_branch_pair")]
