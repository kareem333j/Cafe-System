from django.db import migrations


def scope(table: str) -> migrations.RunSQL:
    return migrations.RunSQL(f"""
        ALTER TABLE {table} ADD CONSTRAINT {table}_pair FOREIGN KEY(tenant_id,branch_id) REFERENCES tenancy_branch(tenant_id,id);
        ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
        CREATE POLICY scoped_read ON {table} FOR SELECT USING (
          tenant_id=nullif(current_setting('cafe.tenant',true),'')::uuid AND branch_id=nullif(current_setting('cafe.branch',true),'')::uuid
        );
        CREATE POLICY scoped_create ON {table} FOR INSERT WITH CHECK (
          tenant_id=nullif(current_setting('cafe.tenant',true),'')::uuid AND branch_id=nullif(current_setting('cafe.branch',true),'')::uuid
        );
    """, f"""
        DROP POLICY scoped_read ON {table};
        DROP POLICY scoped_create ON {table};
        ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} DROP CONSTRAINT {table}_pair;
    """)


class Migration(migrations.Migration):
    dependencies=[("orders","0001_initial")]
    operations=[
        scope("orders_order"),scope("orders_orderevent"),
        migrations.RunSQL("""
            ALTER TABLE orders_orderevent ADD CONSTRAINT order_event_scope FOREIGN KEY(tenant_id,branch_id,order_id) REFERENCES orders_order(tenant_id,branch_id,id);
            ALTER TABLE orders_order ADD CONSTRAINT order_currency CHECK(currency='EGP');
        ""","""
            ALTER TABLE orders_order DROP CONSTRAINT order_currency;
            ALTER TABLE orders_orderevent DROP CONSTRAINT order_event_scope;
        """),
    ]
