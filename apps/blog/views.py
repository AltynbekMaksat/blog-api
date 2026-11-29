from typing import ClassVar

from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.blog.models import (
    Category,
    Comment,
    Post,
    PostStatus,
    Tag,
)
from apps.blog.pagination import PostPagination
from apps.blog.serializers import (
    CategorySerializer,
    CommentCreateSerializer,
    CommentSerializer,
    PostDetailSerializer,
    PostListSerializer,
    PostWriteSerializer,
    TagSerializer,
)


class CategoryViewSet(viewsets.ViewSet):
    permission_classes: ClassVar[list] = [AllowAny]

    def list(self, request):
        categories = Category.objects.all().order_by("name")
        serializer = CategorySerializer(categories, many=True)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


class TagViewSet(viewsets.ViewSet):
    permission_classes: ClassVar[list] = [AllowAny]

    def list(self, request):
        tags = Tag.objects.all().order_by("name")
        serializer = TagSerializer(tags, many=True)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


class PostViewSet(viewsets.ViewSet):
    permission_classes: ClassVar[list] = [AllowAny]

    def get_permissions(self):
        if self.action in (
            "create",
            "partial_update",
            "destroy",
        ):
            return [IsAuthenticated()]

        if self.action == "comments" and self.request.method == "POST":
            return [IsAuthenticated()]

        return [AllowAny()]

    def get_posts_queryset(self):
        return (
            Post.objects.select_related("author", "category")
            .prefetch_related("tags")
            .annotate(
                comments_count=Count("comment", distinct=True),
            )
        )

    def get_post(self, pk):
        if not pk or not pk.isdigit():
            raise Http404

        return get_object_or_404(
            self.get_posts_queryset(),
            pk=pk,
        )

    def check_author(self, post, user):
        if post.author_id != user.id:
            raise PermissionDenied(
                "You do not have permission to modify this post."
            )

    def generate_unique_slug(self, title):
        base_slug = slugify(title) or "post"
        slug = base_slug
        counter = 2

        while Post.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{counter}"
            counter += 1

        return slug

    def list(self, request):
        posts = (
            self.get_posts_queryset()
            .filter(status=PostStatus.PUBLISHED)
            .order_by("-created_at")
        )

        category_slug = request.query_params.get("category")

        if category_slug:
            posts = posts.filter(category__slug=category_slug)

        paginator = PostPagination()
        page = paginator.paginate_queryset(
            posts,
            request,
            view=self,
        )

        serializer = PostListSerializer(page, many=True)

        return paginator.get_paginated_response(serializer.data)

    def retrieve(self, request, pk=None):
        post = self.get_post(pk)

        if (
            post.status == PostStatus.DRAFT
            and (
                not request.user.is_authenticated
                or post.author_id != request.user.id
            )
        ):
            raise Http404

        serializer = PostDetailSerializer(post)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    def create(self, request):
        serializer = PostWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        post = serializer.save(
            author=request.user,
            slug=self.generate_unique_slug(
                serializer.validated_data["title"],
            ),
        )

        post = self.get_posts_queryset().get(pk=post.pk)
        response_serializer = PostDetailSerializer(post)

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, pk=None):
        post = self.get_post(pk)
        self.check_author(post, request.user)

        serializer = PostWriteSerializer(
            post,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        post = self.get_posts_queryset().get(pk=post.pk)
        response_serializer = PostDetailSerializer(post)

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, pk=None):
        post = self.get_post(pk)

        if not request.user.is_staff:
            self.check_author(post, request.user)

        post.delete()

        return Response(
            status=status.HTTP_204_NO_CONTENT,
        )

    @action(
        detail=True,
        methods=["get", "post"],
        url_path="comments",
    )
    def comments(self, request, pk=None):
        post = self.get_post(pk)

        if post.status != PostStatus.PUBLISHED:
            raise Http404

        if request.method == "GET":
            comments = (
                Comment.objects.filter(post=post)
                .select_related("author")
                .order_by("created_at")
            )

            serializer = CommentSerializer(comments, many=True)

            return Response(
                serializer.data,
                status=status.HTTP_200_OK,
            )

        serializer = CommentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        comment = serializer.save(
            post=post,
            author=request.user,
        )

        if comment.author_id != post.author_id:
            from apps.blog.tasks import send_new_comment_email

            send_new_comment_email.delay(comment.id)

        return Response(
            CommentSerializer(comment).data,
            status=status.HTTP_201_CREATED,
        )