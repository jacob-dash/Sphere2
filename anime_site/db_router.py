"""
Database router for read replica support.
"""


class ReadReplicaRouter:
    """
    A router to control database operations with read replicas.
    
    - All write operations go to 'default'
    - Read operations can go to 'replica' for better load distribution
    """

    def db_for_read(self, model, **hints):
        """
        Attempts to read from replica.
        """
        # Use replica for read operations to distribute load
        return "replica"

    def db_for_write(self, model, **hints):
        """
        All writes go to default (primary).
        """
        return "default"

    def allow_relation(self, obj1, obj2, **hints):
        """
        Allow relations if both objects are in the same database pool.
        """
        db_set = {"default", "replica"}
        if obj1._state.db in db_set and obj2._state.db in db_set:
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        """
        All migrations run on default database only.
        """
        return db == "default"
