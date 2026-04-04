.PHONY: help setup db-up db-down db-reset ingest ingest-parcels ingest-zoning \
       ingest-land-use ingest-buildings ingest-transit ingest-roads \
       analyze analyze-morans analyze-did analyze-gwr \
       refresh-views refresh-analysis-views export webmap all clean

help:
	@echo "Mountain View Digital Twin"
	@echo ""
	@echo "Setup:"
	@echo "  make setup              Install Python dependencies"
	@echo "  make db-up              Start PostGIS Docker container"
	@echo "  make db-down            Stop PostGIS container"
	@echo "  make db-reset           Destroy and recreate database"
	@echo ""
	@echo "Ingest:"
	@echo "  make ingest             Run all ingestion scripts"
	@echo "  make ingest-parcels     Ingest parcel boundaries"
	@echo "  make ingest-zoning      Ingest zoning districts"
	@echo "  make ingest-land-use    Ingest land use designations"
	@echo "  make ingest-buildings   Ingest OSM building footprints"
	@echo "  make ingest-transit     Ingest VTA transit stops"
	@echo "  make ingest-roads       Ingest OSM road network"
	@echo ""
	@echo "Analyze:"
	@echo "  make analyze            Run all analysis scripts"
	@echo "  make analyze-morans     Run Moran's I spatial autocorrelation"
	@echo "  make analyze-did        Run Difference-in-Differences"
	@echo "  make analyze-gwr        Run Geographically Weighted Regression"
	@echo ""
	@echo "Export:"
	@echo "  make export             Export GeoJSON for web map"
	@echo "  make webmap             Serve web map locally on :8001"
	@echo ""
	@echo "All-in-one:"
	@echo "  make all                Full pipeline: db-up -> ingest -> analyze -> export"

# ── Setup ────────────────────────────────────────────────
setup:
	pip install -r requirements.txt

db-up:
	docker compose up -d
	@echo "Waiting for PostGIS to be ready..."
	@for i in 1 2 3 4 5 6 7 8 9 10 11 12; do \
		docker compose exec postgis pg_isready -h localhost -U $${PGUSER:-mv_user} > /dev/null 2>&1 && break; \
		echo "  ...not ready yet ($$i/12)"; \
		sleep 3; \
	done
	@docker compose exec postgis pg_isready -h localhost -U $${PGUSER:-mv_user}

db-down:
	docker compose down

db-reset:
	docker compose down -v
	$(MAKE) db-up

# ── Ingestion ────────────────────────────────────────────
ingest-parcels:
	cd scripts && python ingest_parcels.py

ingest-zoning:
	cd scripts && python ingest_zoning.py

ingest-land-use:
	cd scripts && python ingest_land_use.py

ingest-buildings:
	cd scripts && python ingest_buildings.py

ingest-transit:
	cd scripts && python ingest_transit_stops.py

ingest-roads:
	cd scripts && python ingest_roads.py

ingest: ingest-parcels ingest-zoning ingest-land-use ingest-buildings ingest-transit ingest-roads refresh-views

# ── Views ────────────────────────────────────────────────
refresh-views:
	docker compose exec postgis psql -U $${PGUSER:-mv_user} -d $${PGDATABASE:-mv_spatial} \
		-f /docker-entrypoint-initdb.d/002_create_views.sql 2>/dev/null; \
	docker compose exec postgis psql -U $${PGUSER:-mv_user} -d $${PGDATABASE:-mv_spatial} \
		-c "REFRESH MATERIALIZED VIEW mv_parcel_zoning; REFRESH MATERIALIZED VIEW mv_parcel_transit; REFRESH MATERIALIZED VIEW mv_building_density;"

refresh-analysis-views:
	docker compose exec postgis psql -U $${PGUSER:-mv_user} -d $${PGDATABASE:-mv_spatial} \
		-c "REFRESH MATERIALIZED VIEW mv_parcel_analysis;"

# ── Analysis ─────────────────────────────────────────────
analyze-morans:
	cd scripts && python analyze_morans.py

analyze-did:
	cd scripts && python analyze_did.py --cutoff-date 2020-01-01

analyze-gwr:
	cd scripts && python analyze_gwr.py

analyze: analyze-morans analyze-did analyze-gwr refresh-analysis-views

# ── Export ───────────────────────────────────────────────
export:
	cd scripts && python export_webmap.py

webmap:
	@echo "Serving web map at http://localhost:8001"
	cd webmap && python -m http.server 8001

# ── All-in-one ───────────────────────────────────────────
all: db-up ingest analyze export
	@echo ""
	@echo "Pipeline complete. Run 'make webmap' to view results."

# ── Cleanup ──────────────────────────────────────────────
clean:
	rm -rf webmap/data/*.geojson results/*.json
