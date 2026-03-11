
$("#printBtn").click(function(){
                      
    var divContents = $("#report_container").html();
    var report_title = $("#Main_page_title").text()

    if (report_title){
        
    }
    else{
        report_title = "Report"
    }
    var web_color = $("#webcolor").val()
    
        var printWindow = window.open('', '', 'height=800,width=1000');
        printWindow.document.write(`<html><head><title>${report_title}</title>
            <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0-alpha1/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/jstree/3.3.12/themes/default/style.min.css">
        
            <link rel="stylesheet" href="/static/app/css/tree_js_report.css">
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

