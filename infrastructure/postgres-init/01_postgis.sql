-- PostGIS bootstrap executed by the official postgis/postgis image on first
-- startup of the data volume.
--
-- SKYQUAKE X stores coordinates as plain numeric latitude/longitude columns so
-- the same schema runs on SQLite and PostgreSQL. PostGIS is enabled here so
-- future geometry columns (spatial indexes on event footprints, coverage
-- polygons, station buffers) can be added without rebuilding the cluster.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;
