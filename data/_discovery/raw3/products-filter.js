$().ready(function() {

    // 當 min-num 有動就呼叫ajax
    $(".min-num").on("change",function (e) {
        // input name
        var name = DOMPurify.sanitize($(this).attr('name'));
        // 名稱 單位
        var title = $(this).data("tagword");
        var unit = $(this).data("unit");
        // 最大最小值
        var min = DOMPurify.sanitize($(this).val());
        var max = DOMPurify.sanitize($(":input.max-num[name='" + name +"']").val());
        // tag 內容
        var tWord = title + ": " + min + ' ~ ' + max + unit;

        $("#" + name).remove();
        $(".result-box").append(createTag(name, tWord));

        updateResult();
    });

    //當 max-num 有動 就 trigger min-num change
    $(".max-num").on("change",function (e) {
        // input name
        var name = DOMPurify.sanitize($(this).attr('name'));
        var min = $(":input.min-num[name='" + name +"']").trigger("change");
    });

    // 發行人 搜尋欄
    $(".keyword").on("input", "input", function (e) {
        var i = $(this);
        var keyword = i.val();
        if(keyword != ''){

        }
    });

    $("table.stock-table").on("click", "tr.etf", function(){
        var stkno = $(this).attr("stkno");
        $("#form-etfinfo :hidden[name=id]").val(stkno);
        $("#form-etfinfo").submit();
    });

    // sort
    $("table.stock-table").on("click", "thead tr th.sort", function(){
       var sort = DOMPurify.sanitize($(this).data("sort"));
       var orderVal = DOMPurify.sanitize($("input[name='orderBy']").val());
       var orderBy = "ASC";

       if( orderVal != "" && orderVal != undefined){
          if(orderVal == orderBy){
              orderBy = "DESC";
          }
       }

       $("table.stock-table th").removeClass('ASC DESC');
       $(this).addClass(orderBy);

       $("input[name='orderBy']").val(orderBy);
       $("input[name='sort']").val(sort);

       // add class

       console.log("sort", sort);
       console.log("orderBy", orderBy);
       updateResult();
    });
    updateResult();
});

// 勾選/取消勾選 左邊篩選器 -> 長出/刪掉上面篩選結果tag
function checkFilter(obj) {
    var thisObj = $(obj);
    var checked = thisObj.is(":checked");
    var tagId = thisObj.data("tagid");
    var tagWord = thisObj.data("tagword");

    // 看是勾父類別 or 子類別
    if (tagId != undefined){
        if (checked){ // 子類別勾
            // 長tag
            $(".result-box").append(createTag(tagId, tagWord));
        }else{ // 子類別不勾
            // 刪tag
            $("#" + tagId).remove();
        }
    }
    // else{
    //     if (checked){ // 父類別勾
    //         var data = thisObj.parent().closest("ul li").find("input:checkbox");
    //         $.each( data, function( idx, obj1 ) {
    //             var checker = $(obj1);
    //             if(!checker.is(':checked')) {
    //                 //子類別勾 長tag
    //                 checker.prop("checked", true);
    //                 var tWord = checker.data("tagword");
    //                 var tId = checker.data("tagid");
    //                 $(".result-box").append(createTag(tId, tWord));
    //             }
    //         });
    //     }else{ // 父類別不勾
    //         var data = thisObj.parent().closest("ul li").find("input:checkbox");
    //         $.each( data, function( idx, obj1 ) {
    //             var checker = $(obj1);
    //             if(checker.is(':checked')) {
    //                 //子類別不勾 刪tag
    //                 checker.prop("checked", false);
    //                 var tId = checker.data("tagid");
    //                 $("#" + tId).remove();
    //             }
    //         });
    //     }
    // }

    // ajax 長出table
    updateResult();
}

// 刪除篩選結果tag -> 右邊篩選器也要取消勾掉
function delTag(obj) {
    var thisObj = $(obj).parent();
    var tagId = DOMPurify.sanitize(thisObj.attr('id'));
    // 刪除篩選結果tag
    $("#" + tagId).remove();

    // 如果是勾勾 取消勾勾
    var checked = $(".filter-ul").find("input:checkbox:checked[data-tagid='"+tagId+"']");
    if(undefined != checked) {
        checked.prop("checked", false);
    }

    // 沒有id的主題因子
    var tagName =  DOMPurify.sanitize(thisObj.data('name'));
    var check2 = $(".filter-ul").find("input:checkbox:checked[data-tagword='主題因子:"+tagName+"']");
    if(undefined != check2) {
        check2.prop("checked", false);
    }

    //如果是slider 恢復預設值
    var min = $(":input.min-num[name='" + tagId +"']");
    var max = $(":input.max-num[name='" + tagId +"']");
    if(undefined != min.val()) {
        min.val("");
        max.val("");
        min.trigger('change');
        // 這邊要再刪一次 因為trigger change 會長出來
        $("#" + tagId).remove();
        return;
    }

    // ajax 長出table
    updateResult();
}

// tag
function createTag(tId, tWord) {
    var res = "<span class=result-tag id="+ tId +">"+ tWord +"<button onclick='delTag(this)' type=button class=del-btn title=刪除></button></span>";
    return res
}
// ajax 長出table
function updateResult() {
    var status = "fail";
    var respData = null;
    var dataString = $("#filterForm").serialize();
    var tbody = $("table.stock-table tbody");
    // $.ajaxSetup({
    //     async : false,
    //     cache : false
    // })
    console.debug(dataString);
    $("div.loading").show();
    $.post(productsURL, dataString , function(response){
        tbody.fadeOut();
        console.debug(response);
        status = response.status;
        respData = response.data;

        if(status === 'success'){
            tbody.hide();
            tbody.empty();
            $.each( respData, function( idx, obj ) {
                var row = $("#tpl-tr tr").clone();
                // console.log(row.html());
                row.attr("stkno", obj.stockNo);
                row.find("td:eq(0)").text(obj.stockNo);
                row.find("td:eq(1)").text(obj.stockName);
                row.find("td:eq(2)").text(obj.listingDate);
                row.find("td:eq(3)").text(obj.indexName);
                row.find("td:eq(4)").text(obj.totalAv);
                row.find("td:eq(5)").text(obj.close1);
                row.find("td:eq(6)").text(obj.valueYTD);
                row.find("td:eq(7)").text(obj.volumeYTD);
                row.find("td:eq(8)").text(obj.holders);
                // row.find("td:eq(9)").text(obj.rorYTD);
                row.find("td:eq(9)").text(obj.issuer);
                // console.debug(row.html());
                tbody.append(row);
            });
            if (respData.length<=0){
                tbody.append('<tr><td colspan="10">查無符合資料。</td></tr>');
            }
        }
        tbody.fadeIn();
        $("div.loading").hide();
    })
    // console.log("tbody")
    // console.log(tbody)


}

// 產excel
function produceExcel() {
    var dataString = $("#filterForm").serialize();
    var url = produceExcelURL+ "?" + dataString;
    window.open(url, "_blank");
}
