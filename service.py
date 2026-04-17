from sqlalchemy.orm import Session, aliased
from database import SessionLocal
from sqlalchemy import and_, or_
from typing import *
from fastapi import Request, UploadFile, HTTPException, status
from fastapi.responses import RedirectResponse
import models, schemas
import boto3
import jwt
from datetime import datetime
import requests
import math
import os
import random
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from resources import ResourceManager

import httpx


load_dotenv()


def convert_to_datetime(date_string):
    if date_string is None:
        return datetime.now()
    if not date_string.strip():
        return datetime.now()
    if "T" in date_string:
        try:
            return datetime.fromisoformat(date_string.replace("Z", "+00:00"))
        except ValueError:
            date_part = date_string.split("T")[0]
            try:
                return datetime.strptime(date_part, "%Y-%m-%d")
            except ValueError:
                return datetime.now()
    else:
        # Try to determine format based on first segment
        parts = date_string.split("-")
        if len(parts[0]) == 4:
            # Likely YYYY-MM-DD format
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        # Try DD-MM-YYYY format
        try:
            return datetime.strptime(date_string, "%d-%m-%Y")
        except ValueError:
            return datetime.now()

        # Fallback: try YYYY-MM-DD if not already tried
        if len(parts[0]) != 4:
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        return datetime.now()


async def post_image_upload(
    request: Request, db: Session, resources: ResourceManager, image: UploadFile
):

    # S3 Upload Operation - Platform Provisioned
    resource_id, resource_type = resources.get_resource_info(
        "resource_storage_2d391e81381b4ec2aa6f25ab15ce3eb6"
    )
    api_base_path = resources.get_api_base_path(resource_type)

    # Stream file without loading into memory
    await image.seek(0)  # Reset file pointer
    async with httpx.AsyncClient() as client:
        upload_params = {}
        upload_params["object_key"] = image.filename

        upload_response = await client.post(
            f"{resources.platform_base_url}{api_base_path}/{resource_id}/files",
            headers=await resources.get_platform_auth_headers(),
            files={
                "file": (
                    upload_params.get("object_key", image.filename),
                    image.file,
                    image.content_type,
                )
            },
            params=upload_params,
        )
        response_data = upload_response.json()
    image_upload = response_data.get("value", response_data)

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"image_upload": image_upload},
    }
    return res


async def get_users(request: Request, db: Session, resources: ResourceManager):

    query = db.query(models.Users)

    users_all = query.all()
    users_all = (
        [new_data.to_dict() for new_data in users_all] if users_all else users_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_all": users_all},
    }
    return res


async def get_users_id(
    request: Request, db: Session, resources: ResourceManager, id: Union[int, float]
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    users_one = query.first()

    users_one = (
        (users_one.to_dict() if hasattr(users_one, "to_dict") else vars(users_one))
        if users_one
        else users_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_one": users_one},
    }
    return res


async def put_users_id(
    request: Request,
    db: Session,
    resources: ResourceManager,
    raw_data: schemas.PutUsersId,
):
    id: str = raw_data.id
    email: str = raw_data.email
    password: str = raw_data.password
    phone: str = raw_data.phone
    created_at: datetime.datetime = raw_data.created_at

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))
    users_edited_record = query.first()

    if users_edited_record:
        for key, value in {
            "id": id,
            "email": email,
            "phone": phone,
            "password": password,
            "created_at": created_at,
        }.items():
            setattr(users_edited_record, key, value)

        db.commit()

        db.refresh(users_edited_record)

        users_edited_record = (
            users_edited_record.to_dict()
            if hasattr(users_edited_record, "to_dict")
            else vars(users_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_edited_record": users_edited_record},
    }
    return res


async def delete_users_id(
    request: Request, db: Session, resources: ResourceManager, id: Union[int, float]
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        users_deleted = record_to_delete.to_dict()
    else:
        users_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_deleted": users_deleted},
    }
    return res


async def post_image_get(
    request: Request,
    db: Session,
    resources: ResourceManager,
    raw_data: schemas.PostImageGet,
):
    image: str = raw_data.image

    # S3 Download Operation - Platform Provisioned
    resource_id, resource_type = resources.get_resource_info(
        "resource_storage_2d391e81381b4ec2aa6f25ab15ce3eb6"
    )
    api_base_path = resources.get_api_base_path(resource_type)

    try:
        async with httpx.AsyncClient() as client:

            # Generate presigned URL with expiration
            download_response = await client.get(
                f"{resources.platform_base_url}{api_base_path}/{resource_id}/files/{image}?expiration_minutes=1",
                headers=await resources.get_platform_auth_headers(),
            )

        if download_response.status_code == 200:
            response_data = download_response.json()
            file_data = response_data.get("value", {})
            image_reposne = {
                "success": True,
                "file_url": file_data.get("file_url"),
                "file_key": file_data.get("file_key"),
                "content_type": file_data.get("content_type"),
                "size": file_data.get("size"),
                "last_modified": file_data.get("last_modified"),
                "etag": file_data.get("etag"),
                "expires_in": file_data.get("expires_in", 1 * 60),
                "error": None,
            }
        else:
            image_reposne = {
                "success": False,
                "file_url": None,
                "error": download_response.text,
            }
    except Exception as e:
        image_reposne = {
            "success": False,
            "file_url": None,
            "error": f"Failed to download file: {str(e)}",
        }

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"image_reposne": image_reposne},
    }
    return res


async def post_image_delete(
    request: Request,
    db: Session,
    resources: ResourceManager,
    raw_data: schemas.PostImageDelete,
):
    image: str = raw_data.image

    # S3 Delete Operation - Platform Provisioned
    resource_id, resource_type = resources.get_resource_info(
        "resource_storage_2d391e81381b4ec2aa6f25ab15ce3eb6"
    )
    api_base_path = resources.get_api_base_path(resource_type)

    try:
        async with httpx.AsyncClient() as client:
            delete_response = await client.delete(
                f"{resources.platform_base_url}{api_base_path}/{resource_id}/files/{image}",
                headers=await resources.get_platform_auth_headers(),
            )

        if delete_response.status_code == 200:
            response_data = delete_response.json()
            # Extract the actual file delete data from the platform response
            file_data = response_data.get("value", {})
            image_delete = {
                "success": True,
                "message": response_data.get("message", "File deleted successfully"),
                "file_key": file_data.get("file_key", image),
                "deleted": file_data.get("deleted", True),
                "error": None,
            }
        else:
            image_delete = {
                "success": False,
                "message": "Failed to delete file",
                "deleted": False,
                "error": delete_response.text,
            }
    except Exception as e:
        image_delete = {
            "success": False,
            "message": "Failed to delete file",
            "deleted": False,
            "error": f"Exception during delete operation: {str(e)}",
        }

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"image_delete": image_delete},
    }
    return res


async def post_users(
    request: Request,
    db: Session,
    resources: ResourceManager,
    raw_data: schemas.PostUsers,
):
    email: str = raw_data.email
    password: str = raw_data.password
    phone: str = raw_data.phone
    created_at: str = convert_to_datetime(raw_data.created_at)

    record_to_be_added = {
        "email": email,
        "phone": phone,
        "password": password,
        "created_at": created_at,
    }
    new_users = models.Users(**record_to_be_added)
    db.add(new_users)
    db.commit()
    db.refresh(new_users)
    users_inserted_record = new_users.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_inserted_record": users_inserted_record},
    }
    return res
