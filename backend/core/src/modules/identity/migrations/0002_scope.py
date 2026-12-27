from django.db import migrations

class Migration(migrations.Migration):
    dependencies = [("identity","0001_initial"),("tenancy","0002_scope")]
    operations = [migrations.RunSQL("""
        ALTER TABLE identity_branchaccess ADD CONSTRAINT membership_branch_scope
        FOREIGN KEY (tenant_id,branch_id) REFERENCES tenancy_branch(tenant_id,id);
    ""","ALTER TABLE identity_branchaccess DROP CONSTRAINT membership_branch_scope")]
