CREATE CONSTRAINT dev03_entity_id IF NOT EXISTS
FOR (entity:DEV03Entity) REQUIRE entity.entity_id IS UNIQUE
