from django.db import migrations

class Migration(migrations.Migration):
    dependencies=[("tenancy","0003_management")]
    operations=[migrations.RunSQL("""
    CREATE POLICY owner_read ON tenancy_branch FOR SELECT USING (
        tenant_id = NULLIF(current_setting('cafe.owner_tenant',true),'')::uuid
    );
    ALTER TABLE tenancy_setupevent ADD CONSTRAINT event_branch_pair
    FOREIGN KEY(tenant_id,branch_id) REFERENCES tenancy_branch(tenant_id,id);
    ALTER TABLE tenancy_setupevent ENABLE ROW LEVEL SECURITY;
    ALTER TABLE tenancy_setupevent FORCE ROW LEVEL SECURITY;
    CREATE POLICY event_scope ON tenancy_setupevent USING (
      tenant_id = NULLIF(current_setting('cafe.tenant',true),'')::uuid AND
      grant_id = NULLIF(current_setting('cafe.grant',true),'')::uuid
    );
    ""","""
    DROP POLICY event_scope ON tenancy_setupevent;
    ALTER TABLE tenancy_setupevent NO FORCE ROW LEVEL SECURITY;
    ALTER TABLE tenancy_setupevent DISABLE ROW LEVEL SECURITY;
    ALTER TABLE tenancy_setupevent DROP CONSTRAINT event_branch_pair;
    DROP POLICY owner_read ON tenancy_branch;
    """)]
