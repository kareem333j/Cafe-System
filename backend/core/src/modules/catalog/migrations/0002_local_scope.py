from django.db import migrations

def protect(table:str)->migrations.RunSQL:
    return migrations.RunSQL(f"""
        ALTER TABLE {table} ADD CONSTRAINT {table}_branch_pair FOREIGN KEY(tenant_id,branch_id)
            REFERENCES tenancy_branch(tenant_id,id);
        ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY local_menu ON {table} USING (
            tenant_id=NULLIF(current_setting('cafe.tenant',true),'')::uuid AND
            branch_id=NULLIF(current_setting('cafe.branch',true),'')::uuid
        );
    """,f"""
        DROP POLICY local_menu ON {table};
        ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} DROP CONSTRAINT {table}_branch_pair;
    """)

class Migration(migrations.Migration):
    dependencies=[("catalog","0001_local_menu")]
    operations=[
        protect("catalog_category"),protect("catalog_product"),protect("catalog_catalogevent"),
        migrations.RunSQL("""
        ALTER TABLE catalog_product ADD CONSTRAINT local_product_category
        FOREIGN KEY(tenant_id,branch_id,category_id) REFERENCES catalog_category(tenant_id,branch_id,id);
        ""","ALTER TABLE catalog_product DROP CONSTRAINT local_product_category")
    ]
