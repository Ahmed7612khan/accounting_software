

$(".filter_form_tag > select").select2()

$("#id_from_date").attr("type","date")
$("#id_to_date").attr("type","date")




var from_date = $("#id_from_date").val()
var to_date = $("#id_to_date").val()

if(from_date){
    var text = `From ${from_date} - To ${to_date}`
    $('.date_from_to').text(text)
    $('.date_from').text(from_date)
    $('.date_to').text(from_date)

}





$("#printbtnforreport").click(function(){
                     
                     
    // var download = document.getElementById("table_img_tag");
    // var image = document.querySelector("canvas").toDataURL("image/png")
    // .replace("image/png", "image/octet-stream");
    // download.setAttribute("src", image);
    var divContents = $("#pdf_main_div").html();
    var report_title = $("#Main_page_title").text()

    if (report_title){
        
    }
    else{
        report_title = "Report"
    }
    var web_color = $("#webcolor").val()
    
        var printWindow = window.open('', '', 'height=800,width=1000');
        printWindow.document.write(`<html><head><title>${report_title}</title>
            <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
        
            <link rel="stylesheet" href="/static/app/css/report_style.css">
        <style>
          :root {
                --web_color_var: ${web_color};
        }
        body{
            background:white;
        }
        </style>
        `);
        printWindow.document.write('</head><body>');
        
        printWindow.document.write(divContents);
       
        printWindow.document.write('</body></html>');

        printWindow.document.close();
        setTimeout(function(){
            printWindow.print();

        },1500)
        
        
        

})




// function selectreport(){
//     var selected_model_name = $("#filter_models").val()
//     var _csrf = $('input[name="csrfmiddlewaretoken"]').val()
//     console.log(selected_model_name)
//     // run ajax 
//     $.ajax({
//         url:'/reports/',
//         type:'post',
//         data:{
//             csrfmiddlewaretoken : _csrf,
//             model_name : selected_model_name,
//         },
//         dataType:'json',
//         beforeSend:function(){
            
//         },
//         success:function(res){
          
//            console.log("POST OK")
//         }

//     })

//     // end ajax 

// }

// selectreport()