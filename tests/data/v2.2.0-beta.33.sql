BEGIN TRANSACTION;
CREATE TABLE applied_migrations (
                name TEXT PRIMARY KEY,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
INSERT INTO "applied_migrations" VALUES('text_box_split','2026-12-30 05:18:28');
INSERT INTO "applied_migrations" VALUES('text_box_always','2026-12-30 05:18:28');
INSERT INTO "applied_migrations" VALUES('rating_source_server','2026-12-30 05:18:28');
INSERT INTO "applied_migrations" VALUES('api_order_mediux','2026-12-30 05:18:28');
INSERT INTO "applied_migrations" VALUES('overlay_only_rule_preset_v1','2026-12-30 05:18:28');
INSERT INTO "applied_migrations" VALUES('silo_audio_language_v1','2026-12-30 05:18:28');
INSERT INTO "applied_migrations" VALUES('mediux_rest_api_v1','2026-12-30 05:18:28');
INSERT INTO "applied_migrations" VALUES('ignore_labels_to_modes','2026-12-30 05:18:28');
CREATE TABLE arr_id_map (
                tmdb_id TEXT PRIMARY KEY,
                tvdb_id TEXT,
                checked_at REAL
            );
CREATE TABLE arr_tag_sync (
                instance_id TEXT PRIMARY KEY,
                synced_at REAL,
                attempted_at REAL,
                error TEXT
            );
CREATE TABLE arr_tags (
                instance_id TEXT NOT NULL,
                id_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                PRIMARY KEY (instance_id, id_type, item_id)
            );
CREATE TABLE batch_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        media_type TEXT NOT NULL,
        library_id TEXT,
        server_id TEXT,
        template_id TEXT,
        preset_id TEXT,
        state TEXT NOT NULL,
        started_at TEXT,
        finished_at TEXT,
        total INTEGER DEFAULT 0,
        ok INTEGER DEFAULT 0,
        failed INTEGER DEFAULT 0,
        cancelled INTEGER DEFAULT 0,
        skipped INTEGER DEFAULT 0,
        not_sent INTEGER DEFAULT 0,
        poster_fallback INTEGER DEFAULT 0,
        logo_fallback INTEGER DEFAULT 0,
        targets TEXT,
        items_json TEXT
    );
CREATE TABLE collection_cache (
                rating_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                year INTEGER,
                added_at INTEGER,
                poster_url TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                library_id TEXT DEFAULT 'default'
            , tmdb_collection_id INTEGER, server_id TEXT NOT NULL DEFAULT 'plex-1');
CREATE TABLE item_ratings (
                cache_key TEXT PRIMARY KEY,
                data_json TEXT NOT NULL,
                fetched_at REAL NOT NULL
            );
CREATE TABLE label_cache (
                rating_key TEXT PRIMARY KEY,
                labels TEXT, -- JSON array of label names
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
CREATE TABLE list_cache (
                list_url TEXT PRIMARY KEY,
                title TEXT,
                movie_ids_json TEXT NOT NULL,
                show_ids_json TEXT NOT NULL,
                fetched_at REAL NOT NULL
            );
CREATE TABLE list_source_auth (
                provider TEXT PRIMARY KEY,
                data_json TEXT NOT NULL,
                updated_at REAL NOT NULL
            );
CREATE TABLE live_kometa_files (
                id TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                name TEXT,
                library_type TEXT NOT NULL DEFAULT 'movie',
                config_id TEXT,
                interval_hours REAL NOT NULL DEFAULT 6,
                enabled INTEGER NOT NULL DEFAULT 1,
                refresh_posters INTEGER NOT NULL DEFAULT 1,
                last_hash TEXT,
                last_checked_at TEXT,
                last_changed_at TEXT,
                last_status TEXT,
                last_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            , require_approval INTEGER NOT NULL DEFAULT 0, pending_hash TEXT);
CREATE TABLE maintainerr_items (
                media_type TEXT NOT NULL,
                media_server_id TEXT NOT NULL,
                tmdb_id INTEGER,
                tvdb_id INTEGER,
                collection_id INTEGER,
                collection_name TEXT,
                arr_action INTEGER,
                deletion_date TEXT NOT NULL,
                media_server_type TEXT
            );
CREATE TABLE maintainerr_sync (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                fetched_at REAL,
                last_error TEXT,
                last_attempt_at REAL
            );
CREATE TABLE media_server_item_etags (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                etag TEXT NOT NULL,
                PRIMARY KEY (server_id, rating_key)
            );
CREATE TABLE mediux_boxset_autoscan ( server_id TEXT NOT NULL, library_id TEXT NOT NULL, media_type TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0, last_run REAL NOT NULL DEFAULT 0, PRIMARY KEY (server_id, library_id, media_type));
CREATE TABLE mediux_boxset_info ( boxset_id TEXT PRIMARY KEY, title TEXT, creator TEXT, poster TEXT, movie_count INTEGER DEFAULT 0, tv_count INTEGER DEFAULT 0, fetched_at REAL NOT NULL);
CREATE TABLE mediux_boxset_members ( group_id TEXT NOT NULL, media_type TEXT NOT NULL, boxset_id TEXT NOT NULL, tmdb_id INTEGER NOT NULL, set_id TEXT, title TEXT, seen INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (group_id, media_type, boxset_id, tmdb_id));
CREATE TABLE mediux_boxset_sets ( boxset_id TEXT NOT NULL, set_id TEXT NOT NULL, PRIMARY KEY (boxset_id, set_id));
CREATE TABLE mediux_boxsets ( group_id TEXT NOT NULL, media_type TEXT NOT NULL, boxset_id TEXT NOT NULL, title TEXT, creator TEXT, pieces TEXT, with_overlays INTEGER DEFAULT 0, applied_at TEXT, overlay_preset TEXT, follow_new INTEGER DEFAULT 0, server_id TEXT, library_id TEXT, PRIMARY KEY (group_id, media_type, boxset_id));
CREATE TABLE mediux_collection_links ( group_id TEXT NOT NULL, tmdb_collection_id INTEGER NOT NULL, server_id TEXT NOT NULL, rating_key TEXT NOT NULL, PRIMARY KEY (group_id, tmdb_collection_id));
CREATE TABLE mediux_follow_wanted (
        group_id TEXT NOT NULL,
        media_type TEXT NOT NULL,
        item_key TEXT NOT NULL,
        piece TEXT NOT NULL,
        set_id TEXT NOT NULL,
        creator TEXT,
        server_id TEXT NOT NULL,
        library_id TEXT NOT NULL,
        tvdb_id INTEGER,
        with_overlays INTEGER DEFAULT 0,
        overlay_template_id TEXT,
        overlay_preset_id TEXT,
        title TEXT,
        created_at TEXT,
        PRIMARY KEY (group_id, media_type, item_key, piece)
    );
CREATE TABLE mediux_follows (
        group_id TEXT NOT NULL,
        media_type TEXT NOT NULL,
        item_key TEXT NOT NULL,
        piece TEXT NOT NULL,
        season_index INTEGER NOT NULL DEFAULT -1,
        set_id TEXT,
        creator TEXT,
        image_id TEXT,
        with_overlays INTEGER DEFAULT 0,
        status TEXT DEFAULT 'following',
        status_reason TEXT,
        title TEXT,
        updated_at TEXT,
        PRIMARY KEY (group_id, media_type, item_key, piece, season_index)
    );
CREATE TABLE mediux_set_groups ( kind TEXT NOT NULL, set_id TEXT NOT NULL, boxset_id TEXT NOT NULL DEFAULT '', checked_at REAL NOT NULL, PRIMARY KEY (kind, set_id));
CREATE TABLE mediux_title_boxsets ( media_type TEXT NOT NULL, tmdb_id INTEGER NOT NULL, boxset_ids TEXT NOT NULL DEFAULT '', scanned_at REAL NOT NULL, PRIMARY KEY (media_type, tmdb_id));
CREATE TABLE mirror_sync_state (
                source_server_id TEXT NOT NULL,
                source_rating_key TEXT NOT NULL,
                asset_type TEXT NOT NULL,
                target_server_id TEXT NOT NULL,
                target_rating_key TEXT NOT NULL,
                source_hash TEXT NOT NULL,
                synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (source_server_id, source_rating_key, asset_type, target_server_id)
            );
CREATE TABLE movie_cache (
                rating_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                year INTEGER,
                added_at INTEGER,
                tmdb_id INTEGER,
                tvdb_id INTEGER,
                poster_url TEXT,
                logo_url TEXT,
                art_url TEXT,
                square_art_url TEXT,
                labels_json TEXT DEFAULT '[]',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                library_id TEXT DEFAULT 'default'
            , video_resolution TEXT, audio_codec TEXT, audio_channels TEXT, video_codec TEXT, audio_language TEXT, edition TEXT, file_paths_json TEXT, server_id TEXT NOT NULL DEFAULT 'plex-1');
INSERT INTO "movie_cache" VALUES('plex-1-0','The Matrix',1999,NULL,603,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','1','4k','eac3','6','hevc',NULL,NULL,NULL,'plex-1');
INSERT INTO "movie_cache" VALUES('jellyfin-1-0','The Matrix',1999,NULL,603,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','j1','4k','eac3','6','hevc',NULL,NULL,NULL,'jellyfin-1');
INSERT INTO "movie_cache" VALUES('silo-1-0','The Matrix',1999,NULL,603,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','s1','4k','eac3','6','hevc',NULL,NULL,NULL,'silo-1');
INSERT INTO "movie_cache" VALUES('plex-1-1','Heat',1995,NULL,949,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','1','1080p','eac3','6','hevc',NULL,NULL,NULL,'plex-1');
INSERT INTO "movie_cache" VALUES('jellyfin-1-1','Heat',1995,NULL,949,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','j1','1080p','eac3','6','hevc',NULL,NULL,NULL,'jellyfin-1');
INSERT INTO "movie_cache" VALUES('silo-1-1','Heat',1995,NULL,949,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','s1','1080p','eac3','6','hevc',NULL,NULL,NULL,'silo-1');
INSERT INTO "movie_cache" VALUES('plex-1-2','Clerks',1994,NULL,2292,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','1','sd','eac3','6','hevc',NULL,NULL,NULL,'plex-1');
INSERT INTO "movie_cache" VALUES('jellyfin-1-2','Clerks',1994,NULL,2292,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','j1','sd','eac3','6','hevc',NULL,NULL,NULL,'jellyfin-1');
INSERT INTO "movie_cache" VALUES('silo-1-2','Clerks',1994,NULL,2292,NULL,NULL,NULL,NULL,NULL,'[]','2026-12-30 05:18:28','s1','sd','eac3','6','hevc',NULL,NULL,NULL,'silo-1');
CREATE TABLE overlay_assets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_type TEXT,
                width INTEGER,
                height INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
CREATE TABLE overlay_configs (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                elements_json TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            , streaming_region TEXT DEFAULT 'US', conditions_json TEXT, notes TEXT, shape TEXT);
INSERT INTO "overlay_configs" VALUES('o1','Badges','[{"type": "text_label", "text": "{resolution}", "position_x": 0.1, "position_y": 0.1}, {"type": "text_label", "text": "NEW", "position_x": 0.9, "position_y": 0.1, "conditional": true}, {"type": "text_label", "text": "{year}", "position_x": 0.5, "position_y": 0.95}]','2026-12-30 05:18:28','2026-12-30 05:18:28','US',NULL,NULL,NULL);
CREATE TABLE overlay_designs (ref TEXT PRIMARY KEY, look_json TEXT NOT NULL, created_at REAL);
INSERT INTO "overlay_designs" VALUES('ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1','{"96e871fdc42a": {"type": "text_label", "text": "{resolution}", "position_x": 0.1, "position_y": 0.1}, "78b07a13007a": {"type": "text_label", "text": "NEW", "position_x": 0.9, "position_y": 0.1, "conditional": true}, "111321c2346d": {"type": "text_label", "text": "{year}", "position_x": 0.5, "position_y": 0.95}}',1798607908.469408);
CREATE TABLE overlay_only_hashes (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (server_id, rating_key)
            );
CREATE TABLE overlay_refresh_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                group_id TEXT,
                server_id TEXT,
                rating_key TEXT,
                season_index INTEGER,
                title TEXT,
                status TEXT NOT NULL,
                detail TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
CREATE TABLE overlay_state (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                season_index INTEGER NOT NULL DEFAULT -1,
                media_type TEXT NOT NULL,
                library_id TEXT,
                tmdb_id INTEGER,
                title TEXT,
                year INTEGER,
                meta_rating_key TEXT,
                template_id TEXT NOT NULL,
                preset_id TEXT,
                background_url TEXT,
                logo_url TEXT,
                options_json TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                signature TEXT NOT NULL,
                is_collection INTEGER NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (server_id, rating_key, season_index)
            );
INSERT INTO "overlay_state" VALUES('plex-1','plex-1-0',-1,'movie','1',603,'The Matrix',1999,'plex-1-0','uniformlogo','p1','https://image.tmdb.org/t/p/original/603.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "The Matrix", "year": 1999}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "4k", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1999", "design": "111321c2346d"}]','5d9ef1d4b57de3aa6e01a91bf1475f935e5929466d89451296a6e8efa730e268',0,'2026-12-30 05:18:28');
INSERT INTO "overlay_state" VALUES('jellyfin-1','jellyfin-1-0',-1,'movie','j1',603,'The Matrix',1999,'jellyfin-1-0','uniformlogo','p1','https://image.tmdb.org/t/p/original/603.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "The Matrix", "year": 1999}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "4k", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1999", "design": "111321c2346d"}]','5d9ef1d4b57de3aa6e01a91bf1475f935e5929466d89451296a6e8efa730e268',0,'2026-12-30 05:18:28');
INSERT INTO "overlay_state" VALUES('silo-1','silo-1-0',-1,'movie','s1',603,'The Matrix',1999,'silo-1-0','uniformlogo','p1','https://image.tmdb.org/t/p/original/603.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "The Matrix", "year": 1999}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "4k", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1999", "design": "111321c2346d"}]','5d9ef1d4b57de3aa6e01a91bf1475f935e5929466d89451296a6e8efa730e268',0,'2026-12-30 05:18:28');
INSERT INTO "overlay_state" VALUES('plex-1','plex-1-1',-1,'movie','1',949,'Heat',1995,'plex-1-1','uniformlogo','p1','https://image.tmdb.org/t/p/original/949.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "Heat", "year": 1995}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "1080p", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1995", "design": "111321c2346d"}]','89a6d768709545510c23d9c2380044f32d0f48c0da3bec97a9eec23f68996a0d',0,'2026-12-30 05:18:28');
INSERT INTO "overlay_state" VALUES('jellyfin-1','jellyfin-1-1',-1,'movie','j1',949,'Heat',1995,'jellyfin-1-1','uniformlogo','p1','https://image.tmdb.org/t/p/original/949.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "Heat", "year": 1995}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "1080p", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1995", "design": "111321c2346d"}]','89a6d768709545510c23d9c2380044f32d0f48c0da3bec97a9eec23f68996a0d',0,'2026-12-30 05:18:28');
INSERT INTO "overlay_state" VALUES('silo-1','silo-1-1',-1,'movie','s1',949,'Heat',1995,'silo-1-1','uniformlogo','p1','https://image.tmdb.org/t/p/original/949.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "Heat", "year": 1995}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "1080p", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1995", "design": "111321c2346d"}]','89a6d768709545510c23d9c2380044f32d0f48c0da3bec97a9eec23f68996a0d',0,'2026-12-30 05:18:28');
INSERT INTO "overlay_state" VALUES('plex-1','plex-1-2',-1,'movie','1',2292,'Clerks',1994,'plex-1-2','uniformlogo','p1','https://image.tmdb.org/t/p/original/2292.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "Clerks", "year": 1994}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "sd", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1994", "design": "111321c2346d"}]','48ccaf68d3b5fb88db078308329b29d31329c80f30461c1b6ef155791730a337',0,'2026-12-30 05:18:28');
INSERT INTO "overlay_state" VALUES('jellyfin-1','jellyfin-1-2',-1,'movie','j1',2292,'Clerks',1994,'jellyfin-1-2','uniformlogo','p1','https://image.tmdb.org/t/p/original/2292.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "Clerks", "year": 1994}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "sd", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1994", "design": "111321c2346d"}]','48ccaf68d3b5fb88db078308329b29d31329c80f30461c1b6ef155791730a337',0,'2026-12-30 05:18:28');
INSERT INTO "overlay_state" VALUES('silo-1','silo-1-2',-1,'movie','s1',2292,'Clerks',1994,'silo-1-2','uniformlogo','p1','https://image.tmdb.org/t/p/original/2292.jpg',NULL,'{"preset_id": "p1", "overlay_config_ids": ["o1"], "text_color": "#ffffff", "_base_metadata": {"title": "Clerks", "year": 1994}, "_facts": {}, "_designs": "ref:be0fbf5ce77c659ac4cbbe0f3c5ce9e1"}','[{"bucket": "above", "label": "text label", "value": "sd", "design": "96e871fdc42a"}, {"bucket": "above", "label": "text label", "value": "", "design": "78b07a13007a"}, {"bucket": "above", "label": "text label", "value": "1994", "design": "111321c2346d"}]','48ccaf68d3b5fb88db078308329b29d31329c80f30461c1b6ef155791730a337',0,'2026-12-30 05:18:28');
CREATE TABLE overlay_state_parked (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                season_index INTEGER NOT NULL DEFAULT -1,
                library_id TEXT,
                row_json TEXT NOT NULL,
                parked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (server_id, rating_key, season_index)
            );
CREATE TABLE poster_api_cache (
                media_type TEXT NOT NULL,
                tmdb_id INTEGER NOT NULL,
                season_index INTEGER NOT NULL DEFAULT -1,
                preset_key TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL,
                file_path TEXT NOT NULL,
                title TEXT,
                preset_hash TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_served_at TIMESTAMP,
                hits INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (media_type, tmdb_id, season_index, preset_key, source)
            );
CREATE TABLE poster_api_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                media_type TEXT,
                tmdb_id INTEGER,
                season_index INTEGER,
                preset TEXT,
                group_id TEXT,
                result TEXT NOT NULL,
                title TEXT,
                duration_ms INTEGER
            );
CREATE TABLE poster_fingerprints (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                asset_type TEXT NOT NULL DEFAULT 'poster',
                fingerprint TEXT NOT NULL,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                drift_detected_at TIMESTAMP,
                drift_score REAL,
                drift_action TEXT,
                PRIMARY KEY (server_id, rating_key, asset_type)
            );
CREATE TABLE poster_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rating_key TEXT NOT NULL,
                library_id TEXT,
                title TEXT,
                year INTEGER,
                template_id TEXT,
                preset_id TEXT,
                action TEXT NOT NULL, -- saved_local | sent_to_plex
                save_path TEXT,
                source TEXT DEFAULT 'manual', -- manual | batch | auto
                poster_fallback_used INTEGER DEFAULT 0, -- 0/1 boolean
                poster_fallback_template TEXT,
                poster_fallback_preset TEXT,
                logo_fallback_used INTEGER DEFAULT 0, -- 0/1 boolean
                logo_fallback_template TEXT,
                logo_fallback_preset TEXT,
                thumbnail_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            , card_previews TEXT, status TEXT DEFAULT 'success', error_message TEXT, server_id TEXT NOT NULL DEFAULT 'plex-1', detail TEXT);
CREATE TABLE poster_modes (
                group_id TEXT NOT NULL,
                media_type TEXT NOT NULL,
                id_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                manual_mode TEXT,
                rule_mode TEXT,
                rule_reason TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, lost_mode TEXT, lost_reason TEXT, lost_at TEXT, tag_mode TEXT, tag_reason TEXT, set_by TEXT,
                PRIMARY KEY (group_id, media_type, id_type, item_id)
            );
CREATE TABLE poster_retry_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rating_key TEXT NOT NULL UNIQUE,
                media_type TEXT NOT NULL DEFAULT 'movie',
                library_id TEXT,
                template_id TEXT NOT NULL,
                preset_id TEXT NOT NULL,
                title TEXT,
                reason TEXT,
                first_queued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_attempted_at TIMESTAMP,
                retry_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending'
            , server_id TEXT NOT NULL DEFAULT 'plex-1', creator_wait INTEGER NOT NULL DEFAULT 0, sent_creator TEXT, sent_source TEXT);
CREATE TABLE poster_rule_hits (
                group_id TEXT NOT NULL,
                media_type TEXT NOT NULL,
                id_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                hits TEXT NOT NULL,
                PRIMARY KEY (group_id, media_type, id_type, item_id)
            );
CREATE TABLE presets (
                id TEXT PRIMARY KEY,
                template_id TEXT NOT NULL,
                name TEXT NOT NULL,
                options_json TEXT NOT NULL,
                season_options_json TEXT NOT NULL DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, overlay_config_id TEXT,
                UNIQUE(template_id, id)
            );
INSERT INTO "presets" VALUES('p1','uniformlogo','Main','{"text_color": "#ffffff", "overlay_config_ids": ["o1"]}','{}','2026-12-30 05:18:28','2026-12-30 05:18:28',NULL);
CREATE TABLE season_media_info (
                rating_key TEXT PRIMARY KEY,
                server_id TEXT NOT NULL DEFAULT 'plex-1',
                show_rating_key TEXT,
                video_resolution TEXT,
                video_codec TEXT,
                audio_codec TEXT,
                audio_channels TEXT,
                audio_language TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
CREATE TABLE seerr_requests (
                media_type TEXT NOT NULL,
                tmdb_id INTEGER,
                tvdb_id INTEGER,
                requested_by TEXT NOT NULL,
                requested_at TEXT,
                request_status INTEGER,
                is_4k INTEGER,
                media_status INTEGER,
                approved_by TEXT,
                avatar TEXT,
                seasons TEXT,
                season_status TEXT
            , imdb_id TEXT, item_ids TEXT);
CREATE TABLE seerr_sync (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                fetched_at REAL,
                last_error TEXT,
                last_attempt_at REAL
            );
CREATE TABLE server_ratings (
                server_id TEXT NOT NULL,
                rating_key TEXT NOT NULL,
                server_type TEXT NOT NULL,
                media_type TEXT NOT NULL,
                tmdb_id INTEGER,
                audience_rating REAL,
                critic_rating REAL,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (server_id, rating_key)
            );
CREATE TABLE settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                category TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
INSERT INTO "settings" VALUES('apiOrder','["tmdb", "tvdb", "fanart", "mediux"]',NULL,'2026-12-30 05:18:28');
INSERT INTO "settings" VALUES('onboarding_completed','false',NULL,'2026-12-30 05:18:28');
INSERT INTO "settings" VALUES('libraryGroups','[{"id": "g1", "name": "Movies", "mediaType": "movie", "members": [{"serverId": "plex-1", "libraryId": "1"}, {"serverId": "jellyfin-1", "libraryId": "j1"}, {"serverId": "silo-1", "libraryId": "s1"}]}]',NULL,'2026-12-30 05:18:28');
INSERT INTO "settings" VALUES('mediux.enabled','false','mediux','2026-12-30 05:18:28');
INSERT INTO "settings" VALUES('performance.trustedProxies','10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8,::1/128','performance','2026-12-30 05:18:28');
INSERT INTO "settings" VALUES('app.version','v2.2.0-beta.33','app','2026-12-30 05:18:28');
CREATE TABLE streaming_provider_cache (
                tmdb_id     TEXT NOT NULL,
                media_type  TEXT NOT NULL,
                region      TEXT NOT NULL DEFAULT 'US',
                providers_json TEXT DEFAULT '[]',
                fetched_at  INTEGER,
                PRIMARY KEY (tmdb_id, media_type, region)
            );
CREATE TABLE tmdb_cache (
                path TEXT PRIMARY KEY,
                status INTEGER NOT NULL,
                body BLOB,
                fetched_at REAL NOT NULL,
                expires_at REAL NOT NULL
            );
CREATE TABLE tmdb_last_seen (
                media_type TEXT NOT NULL,
                tmdb_id INTEGER NOT NULL,
                season_index INTEGER NOT NULL DEFAULT -1,
                last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (media_type, tmdb_id, season_index)
            );
CREATE TABLE tv_cache (
                rating_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                year INTEGER,
                added_at INTEGER,
                tmdb_id INTEGER,
                tvdb_id INTEGER,
                poster_url TEXT,
                logo_url TEXT,
                art_url TEXT,
                square_art_url TEXT,
                labels_json TEXT DEFAULT '[]',
                seasons_json TEXT DEFAULT '[]',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                library_id TEXT DEFAULT 'default'
            , video_resolution TEXT, audio_codec TEXT, audio_channels TEXT, video_codec TEXT, audio_language TEXT, edition TEXT, file_paths_json TEXT, server_id TEXT NOT NULL DEFAULT 'plex-1');
CREATE TABLE tv_label_cache (
                rating_key TEXT PRIMARY KEY,
                labels TEXT, -- JSON array of label names
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
CREATE INDEX idx_settings_category
            ON settings(category)
        ;
CREATE INDEX idx_presets_template
            ON presets(template_id)
        ;
CREATE INDEX idx_movie_cache_updated
            ON movie_cache(updated_at)
        ;
CREATE INDEX idx_movie_cache_title
            ON movie_cache(title)
        ;
CREATE INDEX idx_movie_cache_library
            ON movie_cache(library_id)
        ;
CREATE INDEX idx_movie_cache_tmdb
            ON movie_cache(tmdb_id)
        ;
CREATE INDEX idx_movie_cache_composite
            ON movie_cache(library_id, rating_key)
        ;
CREATE INDEX idx_movie_cache_server
            ON movie_cache(server_id, rating_key)
        ;
CREATE INDEX idx_tv_cache_updated
            ON tv_cache(updated_at)
        ;
CREATE INDEX idx_tv_cache_title
            ON tv_cache(title)
        ;
CREATE INDEX idx_tv_cache_library
            ON tv_cache(library_id)
        ;
CREATE INDEX idx_tv_cache_tmdb
            ON tv_cache(tmdb_id)
        ;
CREATE INDEX idx_tv_cache_tvdb
            ON tv_cache(tvdb_id)
        ;
CREATE INDEX idx_tv_cache_composite
            ON tv_cache(library_id, rating_key)
        ;
CREATE INDEX idx_tv_cache_server
            ON tv_cache(server_id, rating_key)
        ;
CREATE INDEX idx_collection_cache_updated
            ON collection_cache(updated_at)
        ;
CREATE INDEX idx_collection_cache_title
            ON collection_cache(title)
        ;
CREATE INDEX idx_collection_cache_library
            ON collection_cache(library_id)
        ;
CREATE INDEX idx_poster_history_rating
            ON poster_history(rating_key)
        ;
CREATE INDEX idx_poster_history_library
            ON poster_history(library_id)
        ;
CREATE INDEX idx_poster_history_created
            ON poster_history(created_at DESC)
        ;
CREATE INDEX idx_poster_history_template_preset
            ON poster_history(template_id, preset_id)
        ;
CREATE INDEX idx_overlay_configs_name
            ON overlay_configs(name)
        ;
CREATE INDEX idx_overlay_assets_name
            ON overlay_assets(name)
        ;
CREATE INDEX idx_presets_overlay_config
            ON presets(overlay_config_id)
        ;
CREATE INDEX idx_retry_queue_status
            ON poster_retry_queue(status)
        ;
CREATE INDEX idx_batch_runs_lib ON batch_runs (media_type, library_id, server_id, id);
CREATE INDEX idx_mediux_follows_set ON mediux_follows (set_id, status);
CREATE INDEX idx_overlay_state_library ON overlay_state(server_id, library_id);
CREATE INDEX idx_overlay_refresh_log_group ON overlay_refresh_log(group_id, created_at);
CREATE INDEX idx_server_ratings_tmdb ON server_ratings(media_type, tmdb_id);
CREATE INDEX idx_maintainerr_items_key ON maintainerr_items(media_server_id);
CREATE INDEX idx_maintainerr_items_tmdb ON maintainerr_items(tmdb_id);
CREATE INDEX idx_maintainerr_items_tvdb ON maintainerr_items(tvdb_id);
CREATE INDEX idx_seerr_requests_tmdb ON seerr_requests(tmdb_id);
CREATE INDEX idx_seerr_requests_tvdb ON seerr_requests(tvdb_id);
CREATE INDEX idx_smi_show ON season_media_info(show_rating_key);
CREATE INDEX idx_overlay_state_tmdb ON overlay_state(media_type, tmdb_id, season_index);
CREATE INDEX idx_overlay_state_rk ON overlay_state(rating_key);
CREATE INDEX idx_poster_api_cache_path ON poster_api_cache(file_path);
CREATE INDEX idx_poster_retry_library ON poster_retry_queue(library_id);
CREATE INDEX idx_mediux_follows_item ON mediux_follows(media_type, piece, item_key);
DELETE FROM "sqlite_sequence";
COMMIT;
