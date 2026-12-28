from django.db import migrations

def scoped(name:str)->migrations.RunSQL:
    table="floor_"+name
    return migrations.RunSQL(f"""
    ALTER TABLE {table} ADD CONSTRAINT {table}_pair FOREIGN KEY(tenant_id,branch_id) REFERENCES tenancy_branch(tenant_id,id);
    ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
    CREATE POLICY branch_only ON {table} USING(
      tenant_id=nullif(current_setting('cafe.tenant',true),'')::uuid AND branch_id=nullif(current_setting('cafe.branch',true),'')::uuid
    );
    """,f"""
    DROP POLICY branch_only ON {table};
    ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;
    ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} DROP CONSTRAINT {table}_pair;
    """)

class Migration(migrations.Migration):
    dependencies=[("floor","0001_floor_plan")]
    operations=[
        *[scoped(name) for name in ("layout","area","diningtable","tablecode","visit","floorevent")],
        migrations.RunSQL("""
        ALTER TABLE floor_diningtable ADD CONSTRAINT area_pair FOREIGN KEY(tenant_id,branch_id,area_id) REFERENCES floor_area(tenant_id,branch_id,id);
        ALTER TABLE floor_tablecode ADD CONSTRAINT code_pair FOREIGN KEY(tenant_id,branch_id,table_id) REFERENCES floor_diningtable(tenant_id,branch_id,id);
        ALTER TABLE floor_visit ADD CONSTRAINT visit_pair FOREIGN KEY(tenant_id,branch_id,table_id) REFERENCES floor_diningtable(tenant_id,branch_id,id);
        CREATE POLICY scan_lookup ON floor_tablecode FOR SELECT USING (NOT revoked AND fingerprint=current_setting('cafe.scan',true));
        ""","""
        DROP POLICY scan_lookup ON floor_tablecode;
        ALTER TABLE floor_visit DROP CONSTRAINT visit_pair;
        ALTER TABLE floor_tablecode DROP CONSTRAINT code_pair;
        ALTER TABLE floor_diningtable DROP CONSTRAINT area_pair;
        """)
    ]
