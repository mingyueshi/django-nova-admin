"""Native admin variants backed by product planning records."""
from django.contrib.contenttypes.fields import GenericForeignKey, GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


class ContentNote(models.Model):
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    content_object = GenericForeignKey()
    title = models.CharField("备注主题", max_length=100)
    body = models.TextField("协作说明", max_length=2000)

    class Meta:
        verbose_name = verbose_name_plural = "协作备注"
        ordering = ["pk"]
        indexes = [models.Index(fields=["content_type", "object_id"], name="catalog_note_parent")]

    def __str__(self):
        return self.title


class ProductCollection(models.Model):
    title = models.CharField("专题名称", max_length=120)
    starts_on = models.DateField("开始日期")
    ends_on = models.DateField("结束日期")
    summary = models.TextField("专题说明", blank=True, max_length=2000)
    featured_product = models.ForeignKey(
        "catalog.Product", verbose_name="主推商品", related_name="featured_collections",
        on_delete=models.PROTECT, blank=True, null=True,
        help_text="从专题商品中选一件作为主推商品。",
    )
    products = models.ManyToManyField("catalog.Product", verbose_name="专题商品", related_name="collections")
    notes = GenericRelation(ContentNote, related_query_name="collections")

    class Meta:
        verbose_name = verbose_name_plural = "商品专题"
        ordering = ["-starts_on", "pk"]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValidationError({"ends_on": "结束日期不能早于开始日期。"})


class CollectionStage(models.Model):
    collection = models.ForeignKey(ProductCollection, related_name="stages", on_delete=models.CASCADE)
    title = models.CharField("阶段名称", max_length=100)
    position = models.PositiveSmallIntegerField("顺序", default=1, validators=[MinValueValidator(1)])
    owner = models.ForeignKey("catalog.MemberProfile", verbose_name="负责人", on_delete=models.PROTECT)
    due_on = models.DateField("计划完成日期")
    instructions = models.TextField("执行说明", blank=True, max_length=2000)

    class Meta:
        verbose_name = verbose_name_plural = "执行阶段"
        ordering = ["position", "pk"]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        collection = getattr(self, "collection", None)
        if collection is not None and self.due_on:
            if ((collection.starts_on and self.due_on < collection.starts_on)
                    or (collection.ends_on and self.due_on > collection.ends_on)):
                raise ValidationError({"due_on": "计划完成日期须在专题开始与结束日期之间。"})
