.PHONY: help setup db-up db-down db-reset ingest ingest-parcels ingest-vacancies \
       ingest-evictions ingest-transit analyze analyze-morans analyze-did analyze-gwr \
       refresh-views refresh-risk-views export webmap all clean

help:
	@echo "SF Predictive Spatial Engine"
	@echo ""
	@echo "Setup:"
	@echo "  make setup             Install Python dependencies"
	@echo "  make db-up             Start PostGIS Docker container"
	@echo "  make db-down           Stop PostGIS container"
	@echo "  make db-reset          Destroy and recreate database"
	@echo ""
	@echo "Ingest:"
	@echo "  make ingest            Run all ingestion scripts"
	@echo "  make ingest-parcels    Ingest parcel boundaries"
	@echo "  make ingest-vacancies  Ingest commercial vacancies"
	@echo "  make ingest-evictions  Ingest eviction notices"
	@echo "  make ingest-transit    Ingest transit stops"
	@echo ""
	@echo "Analyze:"
	@echo "  make analyze           Run all analysis scripts"
	@echo "  make analyze-morans    Run Moran's I spatial autocorrelation"
	@echo "  make analyze-did       Run Difference-in-Differences"
	@echo "  make analyze-gwr       Run Geographically Weighted Regression"
	@echo ""
	@echo "Export:"
	@echo "  make export            Export GeoJSON + generate web map"
	@echo "  make webmap            Serve web map locally on :8000"
	@echo ""
	@echo "All-in-one:"
	@echo "  make all               Full pipeline: db-up -> ingest -> analyze -> export"

# ── Setup ────────────────────────────────────────────────
setup:
	pip install -r requirements.txt

db-up:
	docker compose up -d
	@echo "Waiting for PostGIS to be ready..."
	@for i in 1 2 3 4 5 6 7 8 9 10 11 12; do \
		docker compose exec postgis pg_isready -h localhost -U $${PGUSER:-sf_user} > /dev/null 2>&1 && break; \
		echo "  ...not ready yet ($$i/12)"; \
		sleep 3; \
	done
	@docker compose exec postgis pg_isready -h localhost -U $${PGUSER:-sf_user}

db-down:
	docker compose down

db-reset:
	docker compose down -v
	$(MAKE) db-up

# ── Ingestion ────────────────────────────────────────────
ingest-parcels:
	cd scripts && python ingest_parcels.py

ingest-vacancies:
	cd scripts && python ingest_vacancies.py

ingest-evictions:
	cd scripts && python ingest_evictions.py

ingest-transit:
	cd scripts && python ingest_transit_stops.py

ingest: ingest-parcels ingest-vacancies ingest-evictions ingest-transit refresh-views

# ── Views ────────────────────────────────────────────────
refresh-views:
	docker compose exec postgis psql -U $${PGUSER:-sf_user} -d $${PGDATABASE:-sf_spatial} \
		-f /docker-entrypoint-initdb.d/002_create_views.sql 2>/dev/null; \
	docker compose exec postgis psql -U $${PGUSER:-sf_user} -d $${PGDATABASE:-sf_spatial} \
		-c "REFRESH MATERIALIZED VIEW mv_parcel_vacancy; REFRESH MATERIALIZED VIEW mv_parcel_transit;"

refresh-risk-views:
	docker compose exec postgis psql -U $${PGUSER:-sf_user} -d $${PGDATABASE:-sf_spatial} \
		-c "REFRESH MATERIALIZED VIEW mv_parcel_risk;"

# ── Analysis ─────────────────────────────────────────────
analyze-morans:
	cd scripts && python analyze_morans.py

analyze-did:
	cd scripts && python analyze_did.py --cutoff-date 2024-01-01

analyze-gwr:
	cd scripts && python analyze_gwr.py

analyze: analyze-morans analyze-did analyze-gwr refresh-risk-views

# ── Export ───────────────────────────────────────────────
export:
	cd scripts && python export_webmap.py

webmap:
	@echo "Serving web map at http://localhost:8000"
	cd webmap && python -m http.server 8000

# ── All-in-one ───────────────────────────────────────────
all: db-up ingest analyze export
	@echo ""
	@echo "Pipeline complete. Run 'make webmap' to view results."

# ── Cleanup ──────────────────────────────────────────────
clean:
	rm -rf webmap/data/*.geojson results/*.json
