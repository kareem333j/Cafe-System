from django.db import migrations

class Migration(migrations.Migration):
    dependencies = [("tenancy","0001_initial")]
    operations = [migrations.RunSQL("""
        ALTER TABLE tenancy_branch ENABLE ROW LEVEL SECURITY;
        ALTER TABLE tenancy_branch FORCE ROW LEVEL SECURITY;
        CREATE POLICY branch_scope ON tenancy_branch USING (
          tenant_id = NULLIF(current_setting('cafe.tenant', true), '')::uuid
          AND id = NULLIF(current_setting('cafe.branch', true), '')::uuid
        );
    ""","""
        DROP POLICY branch_scope ON tenancy_branch;
        ALTER TABLE tenancy_branch NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE tenancy_branch DISABLE ROW LEVEL SECURITY;
    """)]
