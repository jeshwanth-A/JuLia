"""File and vision asset mixin for ContextStore."""

from __future__ import annotations

# ruff: noqa: F405 - split mixin intentionally imports shared helper surface.

from .context_store_models import *  # noqa: F401,F403


class ContextStoreAssetsMixin:
    def resolve_file_location(self, record: FileRecord) -> Optional[Path]:
        if record.location.startswith("http://") or record.location.startswith("https://"):
            return None
        path = Path(record.location)
        if path.is_absolute():
            return path
        return self.storage_root / path

    def register_file(
        self,
        file_path: Path,
        *,
        title: str = "",
        source: str = "local",
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        query_id: Optional[str] = None,
        related_vision_ids: Optional[List[str]] = None,
        source_tool_name: str = "",
        copy_into_files_root: bool = False,
        preferred_name: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> FileRecord:
        source_path = self._resolve_store_path(Path(file_path))
        if not source_path.exists() or not source_path.is_file():
            raise FileNotFoundError(f"Cannot register missing file: {source_path}")

        target_path = source_path
        if copy_into_files_root and not _is_relative_to(source_path, self.files_dir):
            target_path = self._allocate_managed_file_path(
                source_path,
                preferred_name=preferred_name,
            )
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)

        location = self._to_stored_location(target_path)
        existing = self.get_file_record_by_location(location)
        title_token = str(title or (existing.title if existing is not None else "")).strip()
        if not title_token:
            title_token = target_path.name

        merged_tags = set(existing.tags if existing is not None else [])
        merged_tags.update(_normalize_tags(tags))
        related_ids = set(existing.related_vision_ids if existing is not None else [])
        related_ids.update(str(item).strip() for item in (related_vision_ids or []) if str(item).strip())
        favorite_flag = (
            bool(favorite)
            if favorite is not None
            else (existing.favorite if existing is not None else False)
        )
        if favorite_flag:
            merged_tags.add("favorite")
        else:
            merged_tags.discard("favorite")

        media_type, _encoding = mimetypes.guess_type(str(target_path))
        role_token = str(
            role
            or (existing.role if existing is not None else "")
            or self._infer_file_role(target_path)
        ).strip() or self._infer_file_role(target_path)
        record = FileRecord(
            file_id=existing.file_id if existing is not None else _new_id("file"),
            title=title_token,
            location=location,
            source=str(source or (existing.source if existing is not None else "local")),
            role=role_token,
            description=(
                str(description)
                if description is not None
                else (existing.description if existing is not None else "")
            ),
            notes=(
                str(notes)
                if notes is not None
                else (existing.notes if existing is not None else "")
            ),
            preview=self._preview_from_file(target_path),
            tags=sorted(merged_tags),
            favorite=favorite_flag,
            archived=(
                bool(archived)
                if archived is not None
                else (existing.archived if existing is not None else False)
            ),
            media_type=str(media_type or (existing.media_type if existing is not None else "")),
            size_bytes=int(target_path.stat().st_size),
            query_id=query_id or (existing.query_id if existing is not None else None),
            related_vision_ids=sorted(related_ids),
            source_tool_name=(
                str(source_tool_name or "").strip()
                or (existing.source_tool_name if existing is not None else "")
            ),
            project_id=(
                existing.project_id if existing is not None else self.project_id
            ),
            storage_mode=self._storage_mode_for_path(target_path),
            storage_ref=existing.storage_ref if existing is not None else "",
            created_at=existing.created_at if existing is not None else _utc_now(),
            updated_at=_utc_now(),
            provenance=(
                existing.provenance
                if existing is not None
                else ProvenanceMetadata(
                    created_by=self._created_by_for_source(
                        str(source or "local"),
                        default="system.storage",
                        tool_name=str(source_tool_name or ""),
                    ),
                    source=str(source or "local"),
                )
            ),
        )
        written = self._write_file_record(record)
        self._audit_runtime_crud(
            resource="files",
            operation="update" if existing is not None else "create",
            resource_id=written.file_id,
            before=existing.to_dict() if existing is not None else None,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def update_file(
        self,
        file_id: str,
        *,
        path: Optional[Path | str] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Optional[FileRecord]:
        record = self.get_file_record(file_id)
        if record is None:
            return None
        before_payload = record.to_dict()
        resolved_path: Optional[Path] = None
        if path is not None:
            path_token = str(path).strip()
            if not path_token:
                raise ValueError("path must not be blank")
            resolved_path = self._resolve_store_path(Path(path_token))
            if not resolved_path.exists() or not resolved_path.is_file():
                raise FileNotFoundError(f"Cannot register missing file: {resolved_path}")
            location = self._to_stored_location(resolved_path)
            existing = self.get_file_record_by_location(location)
            if existing is not None and existing.file_id != record.file_id:
                raise ValueError(
                    f"File location is already registered to '{existing.file_id}'"
                )
            record.location = location
        if title is not None:
            token = str(title).strip()
            if token:
                record.title = token
        if description is not None:
            record.description = str(description)
        if notes is not None:
            record.notes = str(notes)
        if tags is not None:
            normalized_tags = _normalize_tags(tags)
            if record.favorite:
                normalized_tags = sorted({*normalized_tags, "favorite"})
            else:
                normalized_tags = [tag for tag in normalized_tags if tag != "favorite"]
            record.tags = normalized_tags
        if role is not None:
            token = str(role).strip()
            if token:
                record.role = token
        if favorite is not None:
            record.favorite = bool(favorite)
            tag_set = set(record.tags)
            if record.favorite:
                tag_set.add("favorite")
            else:
                tag_set.discard("favorite")
            record.tags = sorted(tag_set)
        if archived is not None:
            record.archived = bool(archived)
        resolved_path = resolved_path or self.resolve_file_location(record)
        if resolved_path is not None and resolved_path.exists() and resolved_path.is_file():
            media_type, _encoding = mimetypes.guess_type(str(resolved_path))
            record.media_type = str(media_type or record.media_type)
            record.size_bytes = int(resolved_path.stat().st_size)
            record.preview = self._preview_from_file(resolved_path)
            record.storage_mode = self._storage_mode_for_path(resolved_path)
        record.updated_at = _utc_now()
        written = self._write_file_record(record)
        for asset in self.visions:
            if asset.source_file_id != file_id:
                continue
            asset.location = written.location
            asset.updated_at = written.updated_at
            self._write_vision_record(asset)
        self._audit_runtime_crud(
            resource="files",
            operation="update",
            resource_id=written.file_id,
            before=before_payload,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def update_file_metadata(
        self,
        file_id: str,
        *,
        title: Optional[str] = None,
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Optional[FileRecord]:
        return self.update_file(
            file_id,
            title=title,
            description=description,
            notes=notes,
            tags=tags,
            role=role,
            favorite=favorite,
            archived=archived,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def set_file_favorite(
        self,
        file_id: str,
        favorite: bool = True,
        *,
        audit_actor: str = "user",
    ) -> bool:
        updated = self.update_file_metadata(
            file_id,
            favorite=favorite,
            audit_actor=audit_actor,
        )
        return updated is not None

    def delete_file(
        self,
        file_id: str,
        delete_file: bool = True,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        record = self.get_file_record(file_id)
        if record is None:
            return False
        before_payload = record.to_dict()

        for vision_id in list(record.related_vision_ids):
            asset = self.get_vision(vision_id)
            if asset is None:
                continue
            asset.source_file_id = None
            asset.updated_at = _utc_now()
            self._write_vision_record(asset)

        if delete_file:
            local_path = self.resolve_file_location(record)
            if local_path and local_path.exists() and local_path.is_file():
                try:
                    local_path.relative_to(self.root)
                    local_path.unlink(missing_ok=True)
                except ValueError:
                    pass
                except OSError:
                    pass

        self.files = [item for item in self.files if item.file_id != file_id]
        self._file_record_path(file_id).unlink(missing_ok=True)
        self._save()
        self._audit_runtime_crud(
            resource="files",
            operation="delete",
            resource_id=file_id,
            before=before_payload,
            after={"file_id": file_id, "deleted": True, "delete_file": bool(delete_file)},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def set_vision_favorite(
        self,
        vision_id: str,
        favorite: bool = True,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        """Add or remove the `favorite` tag for a vision asset."""
        asset = self.get_vision(vision_id)
        if asset is None:
            return False
        before_payload = self._build_vision_record(asset).to_dict()

        tags = set(asset.tags)
        original = set(tags)
        if favorite:
            tags.add("favorite")
        else:
            tags.discard("favorite")

        if tags == original:
            if bool(asset.favorite) == bool(favorite):
                return False

        asset.tags = sorted(tags)
        asset.favorite = bool(favorite)
        asset.updated_at = _utc_now()
        self._save()
        updated_record = self._write_vision_record(asset)
        self._audit_runtime_crud(
            resource="visions",
            operation="update",
            resource_id=vision_id,
            before=before_payload,
            after=updated_record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def update_vision_metadata(
        self,
        vision_id: str,
        *,
        title: Optional[str] = None,
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        preview: Optional[str] = None,
        thumbnail_ref: Optional[str] = None,
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Optional[VisionRecord]:
        asset = self.get_vision(vision_id)
        if asset is None:
            return None
        before_payload = self._build_vision_record(asset).to_dict()
        if title is not None:
            token = str(title).strip()
            if token:
                asset.title = token
        if description is not None:
            asset.description = str(description)
        if notes is not None:
            asset.notes = str(notes)
        if tags is not None:
            normalized_tags = _normalize_tags(tags)
            if asset.favorite:
                normalized_tags = sorted({*normalized_tags, "favorite"})
            else:
                normalized_tags = [tag for tag in normalized_tags if tag != "favorite"]
            asset.tags = normalized_tags
        if role is not None:
            token = str(role).strip()
            if token:
                asset.role = token
        if preview is not None:
            asset.preview = str(preview)
        if thumbnail_ref is not None:
            asset.thumbnail_ref = str(thumbnail_ref)
        if favorite is not None:
            tag_set = set(asset.tags)
            if bool(favorite):
                tag_set.add("favorite")
            else:
                tag_set.discard("favorite")
            asset.tags = sorted(tag_set)
            asset.favorite = bool(favorite)
        if archived is not None:
            asset.archived = bool(archived)
        asset.updated_at = _utc_now()
        self._save()
        updated_record = self._write_vision_record(asset)
        self._audit_runtime_crud(
            resource="visions",
            operation="update",
            resource_id=vision_id,
            before=before_payload,
            after=updated_record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return updated_record

    def favorite_asset(
        self,
        asset_id: str,
        favorite: bool,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        return self.set_vision_favorite(
            asset_id,
            favorite=favorite,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def delete_vision(
        self,
        vision_id: str,
        delete_file: bool = True,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        """Delete a vision and remove references from turns and vagueness items."""
        index = next(
            (i for i, asset in enumerate(self.visions) if asset.id == vision_id), -1
        )
        if index < 0:
            return False

        before_payload = self.get_vision_record(vision_id)
        asset = self.visions.pop(index)

        for turn in self.turns:
            if vision_id in turn.vision_ids:
                turn.vision_ids = [
                    item for item in turn.vision_ids if item != vision_id
                ]

        for item in self.vagueness:
            if vision_id in item.linked_vision_ids:
                item.linked_vision_ids = [
                    linked for linked in item.linked_vision_ids if linked != vision_id
                ]

        if asset.source_file_id:
            self._unlink_file_from_vision(asset.source_file_id, vision_id)

        file_backed = bool(
            asset.source_file_id and self.get_file_record(asset.source_file_id) is not None
        )
        if delete_file and not file_backed:
            local_path = self.resolve_location(asset)
            if local_path and local_path.exists() and local_path.is_file():
                try:
                    local_path.relative_to(self.root)
                    local_path.unlink(missing_ok=True)
                except ValueError:
                    pass
                except OSError:
                    pass

        self._vision_record_path(vision_id).unlink(missing_ok=True)

        self._save()
        self._audit_runtime_crud(
            resource="visions",
            operation="delete",
            resource_id=vision_id,
            before=before_payload.to_dict() if before_payload is not None else None,
            after={
                "vision_id": vision_id,
                "deleted": True,
                "delete_file": bool(delete_file),
            },
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def delete_asset(
        self,
        asset_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        return self.delete_vision(
            asset_id,
            delete_file=True,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )


    def create_vision(
        self,
        kind: str,
        title: str,
        source: str,
        location: str,
        preview: str = "",
        tags: Optional[List[str]] = None,
        query_id: Optional[str] = None,
        parent_vision_id: Optional[str] = None,
        description: str = "",
        notes: str = "",
        role: str = "reference",
        thumbnail_ref: str = "",
        favorite: bool = False,
        archived: bool = False,
        source_file_id: Optional[str] = None,
        source_tool_name: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionAsset:
        source_token = str(source or "local").strip() or "local"
        kind_token = str(kind or "").strip()
        if not kind_token:
            kind_token = self._infer_kind_from_suffix(Path(location).suffix.lower())
        title_token = str(title or "").strip() or Path(location).name or _new_id("vision")
        tag_list = _normalize_tags(tags)
        if favorite and "favorite" not in tag_list:
            tag_list.append("favorite")
            tag_list = sorted(tag_list)

        asset = VisionAsset(
            id=_new_id("vision"),
            kind=kind_token,
            title=title_token,
            source=source_token,
            location=location,
            preview=preview,
            description=str(description or ""),
            notes=str(notes or ""),
            role=str(role or "reference").strip() or "reference",
            thumbnail_ref=str(thumbnail_ref or ""),
            tags=tag_list,
            favorite=bool(favorite),
            archived=bool(archived),
            query_id=query_id,
            parent_vision_id=parent_vision_id,
            source_file_id=self._parse_optional_text(source_file_id),
            source_tool_name=str(source_tool_name or "").strip(),
            project_id=self.project_id,
            provenance=ProvenanceMetadata(
                created_by=self._created_by_for_source(
                    source_token,
                    tool_name=str(source_tool_name or ""),
                ),
                parent_id=parent_vision_id,
                source=source_token,
                version="1.0.0",
            ),
        )
        self.visions.append(asset)
        self._save()
        record = self._write_vision_record(asset)
        if asset.source_file_id:
            self._link_file_to_vision(asset.source_file_id, asset.id)
        self._audit_runtime_crud(
            resource="visions",
            operation="create",
            resource_id=asset.id,
            before=None,
            after=record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return asset

    def register_existing_file(
        self,
        file_path: Path,
        kind: Optional[str] = None,
        source: str = "local",
        title: str = "",
        tags: Optional[List[str]] = None,
        query_id: Optional[str] = None,
        parent_vision_id: Optional[str] = None,
        description: str = "",
        notes: str = "",
        role: Optional[str] = None,
        source_tool_name: str = "",
        favorite: bool = False,
        archived: bool = False,
        thumbnail_ref: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionAsset:
        resolved_path = self._resolve_store_path(Path(file_path))
        suffix = resolved_path.suffix.lower()

        if not title:
            title = resolved_path.name

        if kind is None:
            kind = self._infer_kind_from_suffix(suffix)

        file_record = self.register_file(
            resolved_path,
            title=title,
            source=source,
            description=description or None,
            notes=notes or None,
            tags=tags,
            role=role,
            favorite=favorite,
            archived=archived,
            query_id=query_id,
            source_tool_name=source_tool_name,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )
        return self.create_vision(
            kind=kind or self._infer_kind_from_suffix(suffix),
            title=file_record.title,
            source=source,
            location=file_record.location,
            preview=file_record.preview,
            tags=sorted({*file_record.tags, *(_normalize_tags(tags))}),
            query_id=query_id,
            parent_vision_id=parent_vision_id,
            description=description or file_record.description,
            notes=notes or file_record.notes,
            role=str(role or "reference").strip() or "reference",
            thumbnail_ref=(
                str(thumbnail_ref or "")
                or (file_record.location if (kind or self._infer_kind_from_suffix(suffix)) == "image" else "")
            ),
            favorite=favorite,
            archived=archived,
            source_file_id=file_record.file_id,
            source_tool_name=source_tool_name or file_record.source_tool_name,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def import_file(
        self,
        file_path: Path,
        kind: Optional[str] = None,
        source: str = "upload",
        title: str = "",
        tags: Optional[List[str]] = None,
        query_id: Optional[str] = None,
        parent_vision_id: Optional[str] = None,
        description: str = "",
        notes: str = "",
        role: Optional[str] = None,
        source_tool_name: str = "",
        favorite: bool = False,
        archived: bool = False,
        thumbnail_ref: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionAsset:
        src = Path(file_path)
        if not src.exists() or not src.is_file():
            raise FileNotFoundError(f"Cannot import missing file: {src}")

        suffix = src.suffix.lower()
        dest = self.media_dir / f"{_new_id('file')}{suffix}"
        shutil.copy2(src, dest)

        return self.register_existing_file(
            dest,
            kind=kind,
            source=source,
            title=title or src.name,
            tags=tags,
            query_id=query_id,
            parent_vision_id=parent_vision_id,
            description=description,
            notes=notes,
            role=role,
            source_tool_name=source_tool_name,
            favorite=favorite,
            archived=archived,
            thumbnail_ref=thumbnail_ref,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def create_file(
        self,
        *,
        filename: str,
        content: str,
        source: str = "local",
        title: str = "",
        description: str = "",
        notes: str = "",
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        source_tool_name: str = "",
        audit_actor: str = "user",
    ) -> FileRecord:
        seed_path = Path(filename or f"{_new_id('file')}.txt")
        target = self._allocate_managed_file_path(seed_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content or ""), encoding="utf-8")
        return self.register_file(
            target,
            title=title or target.name,
            source=source,
            description=description or None,
            notes=notes or None,
            tags=tags,
            role=role,
            source_tool_name=source_tool_name,
            audit_actor=audit_actor,
        )

    def promote_file_to_vision(
        self,
        file_id: str,
        *,
        kind: Optional[str] = None,
        title: str = "",
        source: str = "",
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        query_id: Optional[str] = None,
        parent_vision_id: Optional[str] = None,
        thumbnail_ref: str = "",
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        source_tool_name: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionAsset:
        record = self.get_file_record(file_id)
        if record is None:
            raise KeyError(f"Unknown file: {file_id}")

        for related_id in record.related_vision_ids:
            existing_asset = self.get_vision(related_id)
            if existing_asset is None or existing_asset.source_file_id != file_id:
                continue
            self.update_vision_metadata(
                related_id,
                title=title or None,
                description=description,
                notes=notes,
                tags=(
                    sorted({*record.tags, *(_normalize_tags(tags))})
                    if tags is not None
                    else None
                ),
                role=role,
                thumbnail_ref=thumbnail_ref or None,
                favorite=favorite,
                archived=archived,
                audit_actor=audit_actor,
                audit_actor_id=audit_actor_id,
            )
            return self.get_vision(related_id) or existing_asset

        resolved_path = self.resolve_file_location(record)
        suffix = resolved_path.suffix.lower() if resolved_path is not None else Path(record.location).suffix.lower()
        kind_token = str(kind or "").strip() or self._infer_kind_from_suffix(suffix)
        return self.create_vision(
            kind=kind_token,
            title=title or record.title,
            source=str(source or record.source or "promote"),
            location=record.location,
            preview=record.preview,
            tags=sorted({*record.tags, *(_normalize_tags(tags))}),
            query_id=query_id or record.query_id,
            parent_vision_id=parent_vision_id,
            description=(
                str(description)
                if description is not None
                else record.description
            ),
            notes=str(notes) if notes is not None else record.notes,
            role=str(role or "reference").strip() or "reference",
            thumbnail_ref=(
                str(thumbnail_ref or "")
                or (record.location if kind_token == "image" else "")
            ),
            favorite=record.favorite if favorite is None else bool(favorite),
            archived=bool(archived) if archived is not None else False,
            source_file_id=record.file_id,
            source_tool_name=source_tool_name or record.source_tool_name,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def resolve_location(self, asset: VisionAsset) -> Optional[Path]:
        if asset.location.startswith("http://") or asset.location.startswith(
            "https://"
        ):
            return None

        path = Path(asset.location)
        if path.is_absolute():
            return path
        return self.storage_root / path

    def _to_stored_location(self, file_path: Path) -> str:
        try:
            return file_path.relative_to(self.storage_root).as_posix()
        except ValueError:
            return str(file_path)

    def _infer_kind_from_suffix(self, suffix: str) -> str:
        if suffix in self.IMAGE_SUFFIXES:
            return "image"
        if suffix in {".stl", ".obj", ".step", ".stp"}:
            return "model"
        if suffix in self.TEXT_PREVIEW_SUFFIXES:
            return "text"
        return "media"

    def _preview_from_file(self, file_path: Path, max_chars: int = 500) -> str:
        if file_path.suffix.lower() not in self.TEXT_PREVIEW_SUFFIXES:
            return ""

        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""

        compact = "\n".join(line.rstrip() for line in content.splitlines()[:12]).strip()
        if len(compact) > max_chars:
            return compact[: max_chars - 3] + "..."
        return compact
